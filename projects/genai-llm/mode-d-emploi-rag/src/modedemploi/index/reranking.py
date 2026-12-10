"""Reranking : relire la question AVEC chaque passage candidat, et reclasser.

Les recherches précédentes calculent l'adresse de la question et celle du passage séparément,
puis les comparent. Un « cross-encoder » lit les deux ensemble, mot à mot, et donne une note
de pertinence. C'est plus juste, mais plus lent : on ne l'applique qu'aux 30 meilleurs candidats
de la recherche hybride, jamais aux 34 680 passages.

Modèle : cross-encoder/mmarco-mMiniLMv2-L12-H384-v1 (gratuit, local, multilingue : entraîné sur
mMARCO, un grand jeu de questions-réponses traduit en 14 langues dont le français).

Option : au plus N passages d'une même fiche dans le résultat, pour laisser de la place
à d'autres fiches (contre les fiches « fourre-tout » comme « Je déménage en France »).
"""

from __future__ import annotations

from collections import Counter

from modedemploi.answer import unite_du_passage


class Reranker:
    """Enveloppe d'un cross-encoder sentence-transformers. Téléchargé la première fois (~470 Mo)."""

    def __init__(self, modele: str, lot: int = 16):
        from sentence_transformers import CrossEncoder  # import ici : lourd, et inutile pour les tests

        self.nom, self.lot = modele, lot
        self._modele = CrossEncoder(modele, device="cpu", max_length=512)

    def noter(self, question: str, textes: list[str]) -> list[float]:
        if not textes:
            return []
        return [float(s) for s in self._modele.predict([(question, t) for t in textes], batch_size=self.lot)]


def diversifier(classement: list[tuple[str, float]], max_par_fiche: int | None) -> list[tuple[str, float]]:
    """Garde l'ordre, mais pas plus de `max_par_fiche` passages d'une même fiche ou d'un même article."""
    if not max_par_fiche:
        return classement
    vus: Counter = Counter()
    garde = []
    for pid, s in classement:
        u = unite_du_passage(pid)
        if vus[u] < max_par_fiche:
            garde.append((pid, s))
            vus[u] += 1
    return garde


class IndexRerank:
    def __init__(self, base, reranker, textes: dict[str, str], candidats: int = 30, max_par_fiche: int | None = None):
        """base : un moteur (hybride en pratique) ; textes : passage_id -> texte lu par le reranker."""
        self.base, self.reranker, self.textes = base, reranker, textes
        self.candidats, self.max_par_fiche = candidats, max_par_fiche

    def chercher(self, question: str, pays: str, k: int = 5) -> list[tuple[str, float]]:
        cands = [pid for pid, _ in self.base.chercher(question, pays, max(k, self.candidats))]
        notes = self.reranker.noter(question, [self.textes[p] for p in cands])
        classement = sorted(zip(cands, notes), key=lambda x: -x[1])
        return diversifier(classement, self.max_par_fiche)[:k]
