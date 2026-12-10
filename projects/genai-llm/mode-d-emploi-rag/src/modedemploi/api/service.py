"""Le service de démonstration : le RAG évalué en phase 5, servi avec un délai maximal et un modèle de repli.

- Le système est exactement celui du test officiel (recherche hybride + consignes v2) : rien n'est retouché.
- Champion d'abord (Gemini Flash-Lite) ; s'il dépasse le délai, est indisponible ou rend deux fois un format
  invalide, on passe au repli (Groq gpt-oss-120b). Si les deux échouent : un message propre, pas une erreur 500.
- Chaque citation est enrichie pour la page : titre, lien vers la source officielle, date de la version.
"""

from __future__ import annotations

import logging
import time

import pandas as pd

from modedemploi.llm.client import LLMClient, QuotaExhausted, TransientError

log = logging.getLogger("modedemploi.api")

NOMS_PAYS = {"FR": "France", "GA": "Gabon"}


class ServiceIndisponible(RuntimeError):
    """Aucun modèle n'a pu répondre (délai dépassé, quota du jour, format invalide)."""


class Service:
    def __init__(self, systemes: list[tuple[str, object]], passages: pd.DataFrame, avertissement: str = ""):
        """systemes : [(nom du modèle, système avec repondre(question, pays))], dans l'ordre d'essai."""
        self.systemes, self.avertissement = systemes, avertissement
        self._passages = passages.set_index("passage_id", drop=False)
        self.nb_passages = len(passages)

    def source(self, pid: str) -> dict:
        """Ce que la page affiche pour une citation. Une citation absente du corpus est signalée, pas cachée."""
        if pid not in self._passages.index:
            return {"id": pid, "titre": "Source introuvable dans le corpus", "url": None, "date": None, "pays": None,
                    "extrait": ""}
        p = self._passages.loc[pid]
        en_tete = p.get("en_tete") if isinstance(p.get("en_tete"), str) and p.get("en_tete") else None
        titre = en_tete or str(p["texte"]).split("\n", 1)[0]
        date = p["date_modif"]
        return {"id": pid, "titre": titre[:200], "url": p.get("url") or None,
                "date": None if pd.isna(date) else pd.Timestamp(date).date().isoformat(),
                "pays": p["pays"], "extrait": str(p["texte"])[:400]}

    def repondre(self, question: str, pays: str) -> dict:
        t0 = time.perf_counter()
        echecs = []
        for nom, systeme in self.systemes:
            try:
                sortie = systeme.repondre(question, pays)
            except (TransientError, QuotaExhausted) as e:
                echecs.append(f"{nom} : {e}")
                log.warning("modèle %s indisponible : %s", nom, e)
                continue
            rep = sortie["reponse"]
            if rep is None:                       # deux sorties invalides : on tente le modèle suivant
                echecs.append(f"{nom} : format invalide ({sortie['erreur']})")
                continue
            d = rep.model_dump()
            citations = list(dict.fromkeys(d.get("citations") or []))
            voisins = [{"texte": v["texte"], "sources": [self.source(c) for c in v.get("citations") or []]}
                       for v in d.get("droits_voisins") or []]
            return {
                "comportement": d["comportement"], "pays": pays, "pays_nom": NOMS_PAYS[pays],
                "reponse": d["reponse"], "renvoi": d.get("renvoi"),
                "sources": [self.source(c) for c in citations], "droits_voisins": voisins,
                "modele": nom, "repli": nom != self.systemes[0][0],
                "latence_s": round(time.perf_counter() - t0, 2), "en_cache": bool(sortie.get("en_cache")),
                "avertissement": self.avertissement,
            }
        raise ServiceIndisponible(" ; ".join(echecs))


def construire_service(cfg: dict) -> Service:
    """Charge les passages, construit l'index hybride (environ 10 à 30 s) et les deux clients LLM."""
    from modedemploi.systems.bm25_llm import charger_passages
    from modedemploi.systems.rag import RAG, construire_hybride

    a = cfg["api"]
    passages = charger_passages(cfg)
    index = construire_hybride(cfg, passages)
    systemes = []
    for nom in (cfg["llm"]["champion"], cfg["llm"]["repli"]):
        # patience réduite : un seul essai, pas d'attente de quota ; au-delà du délai, on passe au suivant
        client = LLMClient.from_config(nom, timeout_s=a["delai_s"], max_retries=1, max_timeouts=0, max_wait_s=1)
        systemes.append((nom, RAG(client, passages, index, k=cfg["evaluation"]["k_recherche"], consignes="v2")))
    return Service(systemes, passages, a["avertissement"])
