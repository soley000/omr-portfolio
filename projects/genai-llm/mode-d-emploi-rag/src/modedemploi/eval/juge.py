"""Le LLM juge : vérifier que chaque affirmation d'une réponse est appuyée par les passages qu'elle cite.

Les faits clés ne voient pas une règle inventée ajoutée à côté d'un bon fait (phase 4 : un CDD gabonais
« renouvelable une seule fois »). Le juge découpe la réponse en affirmations (règle, chiffre, condition, délai,
organisme) et décide, pour chacune, si les passages CITÉS la contiennent.

- Le juge n'est pas le modèle qui a rédigé : Groq gpt-oss-120b juge les réponses de Gemini Flash-Lite
  (un élève ne corrige pas sa propre copie).
- Le juge lui-même peut se tromper : un échantillon de ses verdicts est vérifié à la main (notebook 14).
- Règle de décision (phase 2) : au plus 2 % d'affirmations non appuyées.

    python -m modedemploi.eval.juge rag                 # juge les réponses du RAG sur le dev (modèle : llm.repli, consigne v2)
    python -m modedemploi.eval.juge rag --version v1    # la consigne d'origine (relue depuis le cache)
    python -m modedemploi.eval.juge rag --test-final    # juge la passe du test (consigne v2, celle fixée sur le dev)
"""

from __future__ import annotations

import argparse
import json

from pydantic import BaseModel, Field, ValidationError

from modedemploi.config import load_config
from modedemploi.eval.passe import chemin_sortie
from modedemploi.llm.client import LLMClient, QuotaExhausted, TransientError
from modedemploi.systems.consignes import bloc_passage
from modedemploi.systems.sortie import extraire_json, message_erreur

CONSIGNE_JUGE = """Tu es un vérificateur rigoureux. On te donne une question, une réponse rédigée par un assistant, \
et les passages officiels que cette réponse cite.

1. Découpe la réponse en affirmations factuelles courtes : chaque règle, chiffre, durée, condition, délai, \
organisme ou démarche. Ignore les formules de politesse et les simples reformulations de la question.
2. Pour chaque affirmation, décide si elle est APPUYÉE : le contenu est dit dans les passages, même en d'autres \
mots. Elle n'est PAS appuyée si elle est absente des passages, plus précise qu'eux, ou contredite par eux. \
Ne te sers pas de tes propres connaissances : seuls les passages comptent.
3. Pour une affirmation appuyée, donne l'identifiant du passage qui l'appuie.

Réponds UNIQUEMENT avec un objet JSON :
{"affirmations": [{"texte": "...", "appuyee": true, "preuve": "F1234#001"}, \
{"texte": "...", "appuyee": false, "preuve": null}]}"""



# v2 (25/11, d'après la lecture des verdicts sur le dev) : 7 des 9 affirmations « non appuyées » de la v1 n'étaient
# pas des règles mais des phrases sur les passages eux-mêmes (« les passages ne précisent pas… ») ou des invitations
# à consulter un organisme. Elles ne sont plus comptées comme affirmations. Le reste de la consigne est inchangé.
CONSIGNE_JUGE_V2 = CONSIGNE_JUGE.replace(
    "Ignore les formules de politesse et les simples reformulations de la question.",
    "Ignore les formules de politesse, les simples reformulations de la question, les phrases qui parlent des "
    "passages eux-mêmes (« les passages ne précisent pas… », « les textes fournis n'indiquent pas… ») et les "
    "invitations à consulter un organisme, un site ou un simulateur : ce ne sont pas des affirmations sur les droits.")
assert CONSIGNE_JUGE_V2 != CONSIGNE_JUGE
CONSIGNES_JUGE = {"v1": CONSIGNE_JUGE, "v2": CONSIGNE_JUGE_V2}


class Affirmation(BaseModel):
    texte: str = Field(min_length=1)
    appuyee: bool
    preuve: str | None = None


class Jugement(BaseModel):
    affirmations: list[Affirmation]


def messages_juge(question: str, reponse: str, passages: list[dict], version: str = "v2") -> list[dict]:
    contexte = "\n\n".join(bloc_passage(p) for p in passages) or "(aucun passage cité)"
    return [{"role": "system", "content": CONSIGNES_JUGE[version]},
            {"role": "user", "content": f"Question : {question}\n\nRéponse à vérifier :\n{reponse}\n\n"
                                        f"Passages cités :\n\n{contexte}"}]


def juger(client: LLMClient, question: str, reponse: str, passages: list[dict], version: str = "v2") -> dict:
    """Un jugement : {"affirmations": [...], "erreur": None | str, "latence_s", "jetons"}."""
    messages = messages_juge(question, reponse, passages, version)
    latence = jetons = 0
    erreur = None
    for _ in range(2):
        r = client.chat(messages)
        latence += r.latency_s
        jetons += r.prompt_tokens + r.completion_tokens
        try:
            j = Jugement(**extraire_json(r.content))
            return {"affirmations": [a.model_dump() for a in j.affirmations], "erreur": None,
                    "latence_s": round(latence, 3), "jetons": jetons}
        except (ValueError, ValidationError) as e:
            erreur = message_erreur(e)
            messages = messages + [{"role": "assistant", "content": r.content or ""},
                                   {"role": "user", "content": f"Format invalide ({erreur}). Renvoie seulement l'objet JSON."}]
    return {"affirmations": [], "erreur": erreur, "latence_s": round(latence, 3), "jetons": jetons}


def chemin_jugements(cfg: dict, systeme: str, modele_systeme: str, juge: str, version: str = "v2", split: str = "dev"):
    sortie = chemin_sortie(cfg, systeme, modele_systeme, split)
    return sortie.with_name(f"juge_{version}_{juge}_{sortie.name}")


def juger_passe(systeme: str, juge: str | None = None, cfg: dict | None = None, client: LLMClient | None = None,
                afficher: bool = True, version: str = "v2", split: str = "dev") -> list[dict]:
    """Juge toutes les réponses d'une passe déjà faite qui citent au moins un passage."""
    from modedemploi.eval import jeu
    from modedemploi.systems.bm25_llm import charger_passages

    cfg = cfg or load_config()
    juge = juge or cfg["llm"]["repli"]
    modele_systeme = cfg["llm"]["champion"]
    client = client or LLMClient.from_config(juge)
    questions = {q.id: q for q in jeu.charger(jeu.chemin_jeu(cfg))}
    textes = charger_passages(cfg).set_index("passage_id", drop=False)[["passage_id", "pays", "texte", "date_modif"]]
    with open(chemin_sortie(cfg, systeme, modele_systeme, split), encoding="utf-8") as f:
        sorties = [json.loads(l) for l in f]
    a_juger = [s for s in sorties if s["reponse"] and s["reponse"].get("citations")]
    lignes = []
    for i, s in enumerate(a_juger, start=1):
        rep = s["reponse"]
        cites = [c for c in rep["citations"] if c in textes.index]
        try:
            j = juger(client, questions[s["id"]].question, rep["reponse"], textes.loc[cites].to_dict("records"), version)
        except QuotaExhausted as e:
            print(f"\nArrêt : {e}. Relancer plus tard : les jugements faits sont dans le cache.")
            break
        except TransientError as e:
            j = {"affirmations": [], "erreur": f"technique : {e}", "latence_s": None, "jetons": 0}
        lignes.append({"id": s["id"], "comportement": rep["comportement"], "citations": rep["citations"],
                       "reponse": rep["reponse"], **j})
        if afficher:
            n = len(j["affirmations"])
            print(f"{i:2}/{len(a_juger)} {s['id']:7} {n} affirmations, "
                  f"{sum(not a['appuyee'] for a in j['affirmations'])} non appuyée(s)", flush=True)
    chemin = chemin_jugements(cfg, systeme, modele_systeme, juge, version, split)
    with open(chemin, "w", encoding="utf-8") as f:
        for l in lignes:
            f.write(json.dumps(l, ensure_ascii=False) + "\n")
    return lignes


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("systeme", help="système déjà passé sur le dev (ex. rag, bm25_llm_v2)")
    p.add_argument("--juge", help="modèle juge de configs/llm.yaml (défaut : llm.repli)")
    p.add_argument("--version", default="v2", choices=["v1", "v2"], help="consigne du juge (défaut : v2)")
    p.add_argument("--test-final", action="store_true", help="juger la passe du test (déjà faite avec passe --test-final)")
    a = p.parse_args()
    from modedemploi.eval.grading import taux_non_appuyees
    lignes = juger_passe(a.systeme, a.juge, version=a.version, split="test" if a.test_final else "dev")
    print(f"\n{len(lignes)} réponses jugées ; affirmations non appuyées : {taux_non_appuyees(lignes):.1%} ; "
          f"jugements invalides : {sum(bool(l['erreur']) for l in lignes)}")


if __name__ == "__main__":
    main()
