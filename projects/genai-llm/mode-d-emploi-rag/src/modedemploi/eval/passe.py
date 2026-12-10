"""Lancer un système sur les questions du dev (ou, une seule fois, du test) et garder les sorties.

    python -m modedemploi.eval.passe sans_contexte              # modèle principal (config.yaml : llm.champion)
    python -m modedemploi.eval.passe sans_contexte --modele gpt_oss
    python -m modedemploi.eval.passe bm25_llm                   # référence 2 : BM25 + LLM (consignes v1)
    python -m modedemploi.eval.passe bm25_llm_v2                # référence 2 avec les consignes v2
    python -m modedemploi.eval.passe rag                        # RAG : hybride + LLM (consignes v2)

    python -m modedemploi.eval.passe rag --test-final           # LE test : une seule ouverture par système
    python -m modedemploi.eval.passe rag --test-final --reprise # terminer une passe de test interrompue

Chaque appel est gardé dans le cache du client : relancer ne coûte rien, et une passe arrêtée par le quota
du jour reprend là où elle s'était arrêtée.

Le jeu de test ne s'ouvre qu'une fois par système : chaque ouverture est inscrite dans
runs/ouvertures_test.json, et une seconde ouverture est refusée (sauf --reprise, pour finir une passe coupée).
"""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime

from modedemploi.config import data_dir, load_config
from modedemploi.eval import jeu
from modedemploi.llm.client import LLMClient, QuotaExhausted, TransientError
from modedemploi.systems.bm25_llm import Bm25LLM
from modedemploi.systems.rag import RAG
from modedemploi.systems.sans_contexte import SansContexte

# Chaque système se construit à partir du client LLM et de la configuration.
SYSTEMES = {
    "sans_contexte": lambda client, cfg: SansContexte(client),
    "bm25_llm": Bm25LLM.depuis_config,
    "bm25_llm_v2": lambda client, cfg: Bm25LLM.depuis_config(client, cfg, consignes="v2"),
    "rag": RAG.depuis_config,
}


def chemin_sortie(cfg: dict, systeme: str, modele: str, split: str = "dev"):
    return data_dir(cfg) / "runs" / f"{systeme}_{modele}_{split}.jsonl"


def chemin_ouvertures(cfg: dict):
    return data_dir(cfg) / "runs" / "ouvertures_test.json"


def ouvrir_test(cfg: dict, systeme: str, modele: str, reprise: bool = False) -> None:
    """Inscrit l'ouverture du test pour ce système ; refuse une seconde ouverture (sauf reprise d'une passe coupée)."""
    chemin = chemin_ouvertures(cfg)
    ouvertures = json.loads(chemin.read_text(encoding="utf-8")) if chemin.exists() else []
    deja = [o for o in ouvertures if o["systeme"] == systeme and o["modele"] == modele]
    if deja and not reprise:
        raise PermissionError(f"Test déjà ouvert pour {systeme} / {modele} le {deja[0]['date']}. "
                              "Une seule ouverture : --reprise seulement pour terminer une passe interrompue.")
    ouvertures.append({"systeme": systeme, "modele": modele, "date": datetime.now().isoformat(timespec="seconds"),
                       "reprise": bool(deja)})
    chemin.parent.mkdir(parents=True, exist_ok=True)
    chemin.write_text(json.dumps(ouvertures, ensure_ascii=False, indent=2), encoding="utf-8")


def lire_sorties(cfg: dict, systeme: str, modele: str | None = None, split: str = "dev") -> list[dict]:
    """Relit une passe déjà faite, sans rien relancer (le notebook du test lit ainsi les sorties).
    La réponse est reconstruite en objet Answer (ou ReponseLibre pour le LLM seul)."""
    from modedemploi.answer import Answer
    from modedemploi.systems.sortie import ReponseLibre

    modele = modele or cfg["llm"]["champion"]
    classe = ReponseLibre if systeme == "sans_contexte" else Answer
    with open(chemin_sortie(cfg, systeme, modele, split), encoding="utf-8") as f:
        lignes = [json.loads(l) for l in f]
    return [{**l, "reponse": classe(**l["reponse"]) if l["reponse"] else None} for l in lignes]


def lancer(systeme: str, modele: str | None = None, cfg: dict | None = None, client: LLMClient | None = None,
           afficher: bool = True, split: str = "dev", test_final: bool = False, reprise: bool = False) -> list[dict]:
    """Passe complète sur le dev (ou le test). Renvoie une ligne par question ; écrit aussi un fichier .jsonl."""
    cfg = cfg or load_config()
    modele = modele or cfg["llm"]["champion"]
    if split == "test":
        if not test_final:
            raise PermissionError("Le jeu de test ne s'ouvre qu'une fois, avec test_final=True (--test-final).")
        ouvrir_test(cfg, systeme, modele, reprise)
    client = client or LLMClient.from_config(modele)
    sys_ = SYSTEMES[systeme](client, cfg)
    questions = [q for q in jeu.charger(jeu.chemin_jeu(cfg)) if q.split == split]
    lignes = []
    for i, q in enumerate(questions, start=1):
        try:
            sortie = sys_.repondre(q.question, q.pays)
        except QuotaExhausted as e:
            print(f"\nArrêt : {e}. Relancer plus tard : les {i - 1} réponses déjà obtenues sont dans le cache.")
            break
        except TransientError as e:
            sortie = {"reponse": None, "brut": None, "latence_s": None, "jetons": 0, "essais": 0,
                      "erreur": f"technique : {e}", "en_cache": False}
        lignes.append({"id": q.id, **sortie})
        if afficher:
            etat = "cache" if sortie.get("en_cache") else f"{sortie['latence_s']} s"
            print(f"{i:2}/{len(questions)} {q.id:7} {etat}", flush=True)
    sortie_path = chemin_sortie(cfg, systeme, modele, split)
    sortie_path.parent.mkdir(parents=True, exist_ok=True)
    with open(sortie_path, "w", encoding="utf-8") as f:
        for l in lignes:
            rep = l["reponse"]
            f.write(json.dumps({**l, "reponse": rep.model_dump() if rep else None}, ensure_ascii=False) + "\n")
    return lignes


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("systeme", choices=sorted(SYSTEMES))
    p.add_argument("--modele", help="nom d'un modèle de configs/llm.yaml (défaut : llm.champion)")
    p.add_argument("--test-final", action="store_true", help="passe sur le jeu de test (une seule fois)")
    p.add_argument("--reprise", action="store_true", help="avec --test-final : terminer une passe interrompue")
    a = p.parse_args()
    t0 = time.perf_counter()
    try:
        lignes = lancer(a.systeme, a.modele, split="test" if a.test_final else "dev",
                        test_final=a.test_final, reprise=a.reprise)
    except PermissionError as e:
        raise SystemExit(f"Refusé : {e}")
    print(f"\n{len(lignes)} questions en {time.perf_counter() - t0:.0f} s ; "
          f"sorties invalides : {sum(l['reponse'] is None for l in lignes)}")


if __name__ == "__main__":
    main()
