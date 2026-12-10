"""Recherche par mots-clés (BM25), filtrée par pays : la référence de la phase 4.

BM25 compte les mots de la question présents dans chaque passage, en donnant plus de poids
aux mots rares (« prud'hommes » pèse plus que « travail ») et en pénalisant un peu les passages longs.
C'est l'ancêtre des moteurs de recherche, toujours redoutable sur des textes administratifs.

Le filtre pays n'est pas un réglage : il y a un index par pays, et une question française
ne peut physiquement pas recevoir un article gabonais.
"""

from __future__ import annotations

import re

import bm25s
import numpy as np
import pandas as pd

from modedemploi.text import normalize

# Mots vides français, écrits sans accents (le texte est normalisé avant). On garde la négation
# (« pas », « ne ») : elle compte peu pour BM25, et « ne peut pas refuser » reste lisible.
MOTS_VIDES = set("""
a au aux avec ce ces c cela celle celles celui ceux d dans de des du elle elles en et etc eu
il ils j je l la le les leur leurs lui m ma mais me mes moi mon n nos notre nous on ou par
pour qu que quel quelle quelles quels qui s sa se ses si son sur t ta te tes toi ton tu un une
vos votre vous y est sont etre ete avoir ai as avez ont suis es sommes etes cette cet
""".split())

_MOT = re.compile(r"[a-z0-9]+")


def _stemmer(nom: str | None):
    if not nom:
        return None
    import Stemmer  # PyStemmer : racinisation Snowball (« congés » et « congé » -> « cong »)
    return Stemmer.Stemmer(nom)


def jetons(texte: str, stemmer=None) -> list[str]:
    """Texte -> mots normalisés (minuscules, sans accents), sans mots vides, racinisés si demandé.
    L'apostrophe sépare les mots : « l'employeur » -> « employeur »."""
    mots = [m for m in _MOT.findall(normalize(texte)) if m not in MOTS_VIDES]
    return stemmer.stemWords(mots) if stemmer else mots


class IndexBM25:
    """Un index BM25 par pays, construit en mémoire à partir de la table des passages."""

    def __init__(self, passages: pd.DataFrame, stemmer: str | None = "french", k1: float = 1.5, b: float = 0.75):
        self.reglages = {"stemmer": stemmer, "k1": k1, "b": b}
        self._stemmer = _stemmer(stemmer)
        self._ids: dict[str, np.ndarray] = {}
        self._index: dict[str, bm25s.BM25] = {}
        for pays, part in passages.groupby("pays"):
            corpus = [jetons(t, self._stemmer) for t in part["texte"]]
            index = bm25s.BM25(k1=k1, b=b)
            index.index(corpus, show_progress=False)
            self._ids[pays] = part["passage_id"].to_numpy()
            self._index[pays] = index

    @property
    def pays(self) -> list[str]:
        return sorted(self._index)

    def taille(self, pays: str) -> int:
        return len(self._ids[pays])

    def chercher(self, question: str, pays: str, k: int = 5) -> list[tuple[str, float]]:
        """Les k passages les plus proches de la question, dans le pays demandé uniquement."""
        if pays not in self._index:
            raise ValueError(f"Pays inconnu : {pays!r} (index disponibles : {self.pays})")
        requete = jetons(question, self._stemmer)
        if not requete:
            return []
        k = min(k, self.taille(pays))
        docs, scores = self._index[pays].retrieve([requete], k=k, show_progress=False)
        ids = self._ids[pays]
        return [(str(ids[i]), float(s)) for i, s in zip(docs[0], scores[0]) if s > 0]
