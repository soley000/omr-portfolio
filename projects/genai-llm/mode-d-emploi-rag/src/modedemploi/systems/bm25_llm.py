"""Référence 2 : BM25 + LLM. Le moteur par mots-clés (filtré par pays) trouve k passages,
le LLM rédige la réponse en les citant. C'est le système simple complet que le RAG devra battre.

Sans pays, aucune recherche : le LLM ne reçoit aucun passage et doit demander le pays.
La réponse doit respecter le format `Answer` (citations obligatoires pour répondre) ;
une sortie invalide a droit à un seul nouvel essai, avec l'erreur expliquée.
"""

from __future__ import annotations

import time

import pandas as pd
from pydantic import ValidationError

from modedemploi.answer import Answer
from modedemploi.config import data_path
from modedemploi.index.bm25 import IndexBM25
from modedemploi.llm.client import LLMClient
from modedemploi.systems.consignes import messages_avec_contexte
from modedemploi.systems.sortie import extraire_json, message_erreur

COLONNES_CONTEXTE = ["passage_id", "pays", "texte", "date_modif", "url"]


def charger_passages(cfg: dict) -> pd.DataFrame:
    """Les derniers passages France et Gabon (phase 1)."""
    fr = pd.read_parquet(sorted(data_path(cfg, "processed_france").glob("passages_*.parquet"))[-1])
    ga = pd.read_parquet(sorted(data_path(cfg, "processed_gabon").glob("passages_*.parquet"))[-1])
    return pd.concat([fr, ga], ignore_index=True)


class Bm25LLM:
    nom = "bm25_llm"

    def __init__(self, client: LLMClient, passages: pd.DataFrame, index, k: int = 5, consignes: str = "v1"):
        """index : tout moteur qui a chercher(question, pays, k) (BM25 ici, hybride pour le RAG)."""
        self.client, self.index, self.k, self.consignes = client, index, k, consignes
        self._passages = passages.set_index("passage_id", drop=False)[COLONNES_CONTEXTE]

    @classmethod
    def depuis_config(cls, client: LLMClient, cfg: dict, consignes: str = "v1") -> "Bm25LLM":
        passages = charger_passages(cfg)
        b = cfg["recherche"]["bm25"]
        index = IndexBM25(passages, stemmer=b["stemmer"], k1=b["k1"], b=b["b"])
        return cls(client, passages, index, k=cfg["evaluation"]["k_recherche"], consignes=consignes)

    def chercher(self, question: str, pays: str | None) -> list[dict]:
        if pays is None:
            return []
        ids = [pid for pid, _ in self.index.chercher(question, pays, self.k)]
        return self._passages.loc[ids].to_dict("records")

    def repondre(self, question: str, pays: str | None) -> dict:
        t0 = time.perf_counter()
        contexte = self.chercher(question, pays)
        recherche_s = time.perf_counter() - t0          # compté dans la latence : l'utilisateur l'attend aussi
        messages = messages_avec_contexte(question, pays, contexte, self.consignes)
        latence, jetons = recherche_s, 0
        erreur = None
        for essai in range(2):
            r = self.client.chat(messages)
            latence += r.latency_s
            jetons += r.prompt_tokens + r.completion_tokens
            try:
                rep = Answer(**extraire_json(r.content))
                return {"reponse": rep, "brut": r.content, "contexte": [p["passage_id"] for p in contexte],
                        "latence_s": round(latence, 3), "recherche_s": round(recherche_s, 3), "jetons": jetons, "essais": essai + 1, "erreur": None,
                        "en_cache": r.cached}
            except (ValueError, ValidationError) as e:
                erreur = message_erreur(e)
                messages = messages + [{"role": "assistant", "content": r.content or ""},
                                       {"role": "user", "content": f"Format invalide ({erreur}). "
                                        "Renvoie seulement l'objet JSON demandé."}]
        return {"reponse": None, "brut": r.content, "contexte": [p["passage_id"] for p in contexte],
                "latence_s": round(latence, 3), "recherche_s": round(recherche_s, 3), "jetons": jetons, "essais": 2, "erreur": erreur, "en_cache": r.cached}
