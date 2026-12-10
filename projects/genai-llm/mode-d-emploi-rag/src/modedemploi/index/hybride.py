"""Recherche hybride : combiner les mots (BM25) et le sens (embeddings).

Les deux moteurs ne ratent pas les mêmes questions : on fusionne leurs classements.
Méthode : la fusion par rangs réciproques (RRF, « Reciprocal Rank Fusion »).
Chaque passage reçoit 1 / (60 + son rang) dans chaque classement, et on additionne.

- un passage 1er chez BM25 et 1er chez le sens : 1/61 + 1/61 ≈ 0,0328 (le meilleur possible) ;
- 1er chez l'un, absent chez l'autre : 1/61 ≈ 0,0164 ;
- 3e chez l'un et 4e chez l'autre : 1/63 + 1/64 ≈ 0,0315, devant le précédent.

On n'additionne que des rangs, jamais les scores bruts : ceux de BM25 (8,8…) et ceux du sens (0,89…)
ne sont pas sur la même échelle. La constante 60 est la valeur d'usage (article d'origine, 2009) :
elle évite qu'une seule 1re place écrase tout.
"""

from __future__ import annotations

from collections import defaultdict


class IndexHybride:
    def __init__(self, *moteurs, constante: int = 60, profondeur: int = 50):
        """moteurs : objets qui ont une méthode chercher(question, pays, k) -> [(passage_id, score)]."""
        self.moteurs, self.constante, self.profondeur = moteurs, constante, profondeur

    def chercher(self, question: str, pays: str, k: int = 5) -> list[tuple[str, float]]:
        scores: dict[str, float] = defaultdict(float)
        for moteur in self.moteurs:
            for rang, (pid, _) in enumerate(moteur.chercher(question, pays, max(k, self.profondeur)), start=1):
                scores[pid] += 1 / (self.constante + rang)
        classement = sorted(scores.items(), key=lambda x: (-x[1], x[0]))
        return [(pid, round(s, 6)) for pid, s in classement[:k]]
