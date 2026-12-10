"""Évaluation de la recherche seule : le bon passage est-il parmi les k premiers ?

Ne regarde que les questions qui ont des fiches ou articles attendus et un pays.
Le jeu de test reste fermé : on ne l'ouvre qu'une fois, en phase 5, avec test_final=True.
"""

from __future__ import annotations

from collections.abc import Callable

import pandas as pd

from modedemploi.answer import unite_du_passage
from modedemploi.eval.grading import hit_at_k, premier_rang, reciprocal_rank
from modedemploi.eval.questions import QuestionRef

Chercheur = Callable[[str, str, int], list[tuple[str, float]]]


def evaluer_recherche(questions: list[QuestionRef], chercher: Chercheur, k: int = 5,
                      split: str = "dev", profondeur: int = 20, test_final: bool = False) -> pd.DataFrame:
    """Une ligne par question notée : rang du premier bon passage (jusqu'à `profondeur`), hit@k, rang réciproque."""
    if split == "test" and not test_final:
        raise PermissionError("Le jeu de test ne s'ouvre qu'une fois, en phase 5 (test_final=True).")
    lignes = []
    for q in questions:
        if q.split != split or not q.unites_attendues or q.pays is None:
            continue
        trouves = [pid for pid, _ in chercher(q.question, q.pays, profondeur)]
        rang = premier_rang(trouves, q.unites_attendues)
        lignes.append({
            "id": q.id, "pays": q.pays, "comportement": q.comportement_attendu, "type": q.type,
            "question": q.question, "attendues": q.unites_attendues,
            "rang": rang, "hit": hit_at_k(trouves, q.unites_attendues, k),
            "rr": reciprocal_rank(trouves[:profondeur], q.unites_attendues),
            "top": [unite_du_passage(p) for p in trouves[:k]],
        })
    df = pd.DataFrame(lignes)
    if not df.empty:
        df["rang"] = df["rang"].astype("Int64")   # entier, vide si non trouvé dans les `profondeur` premiers
    return df


def resume(resultats: pd.DataFrame, k: int = 5) -> pd.DataFrame:
    """Taux de passage trouvé @k et MRR, au total et par pays."""
    par_pays = resultats.groupby("pays").agg(questions=("id", "size"), hit=("hit", "mean"), MRR=("rr", "mean"))
    total = pd.DataFrame({"questions": [len(resultats)], "hit": [resultats["hit"].mean()],
                          "MRR": [resultats["rr"].mean()]}, index=["Total"])
    return pd.concat([par_pays, total]).rename(columns={"hit": f"hit@{k}"})
