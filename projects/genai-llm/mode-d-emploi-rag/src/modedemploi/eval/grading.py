"""Notation d'une passe d'évaluation (barème fixé le 20/11/2026, avant toute mesure).

Deux temps, comme un exposé : a-t-on trouvé les bons documents (recherche),
puis la réponse dit-elle juste, sans rien inventer, dans le bon pays (réponse) ?
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np

from modedemploi.answer import Answer, pays_du_passage, unite_du_passage
from modedemploi.eval.questions import QuestionRef
from modedemploi.text import normalize


# ---------- Recherche ----------

def premier_rang(trouves: Sequence[str], attendues: Sequence[str]) -> int | None:
    """Rang (à partir de 1) du premier passage trouvé qui appartient à une fiche ou un article attendu."""
    attendues = set(attendues)
    for rang, pid in enumerate(trouves, start=1):
        if unite_du_passage(pid) in attendues:
            return rang
    return None


def hit_at_k(trouves: Sequence[str], attendues: Sequence[str], k: int) -> float:
    """1 si un bon passage est parmi les k premiers, sinon 0."""
    r = premier_rang(trouves, attendues)
    return float(r is not None and r <= k)


def reciprocal_rank(trouves: Sequence[str], attendues: Sequence[str]) -> float:
    """1 au rang 1, 1/2 au rang 2, … 0 si aucun bon passage (moyenne sur les questions : MRR)."""
    r = premier_rang(trouves, attendues)
    return 1.0 / r if r else 0.0


# ---------- Réponse ----------

def faits_presents(reponse: str, faits: list[list[str]]) -> float:
    """Part des faits clés présents dans la réponse (un fait est présent si une de ses variantes l'est)."""
    if not faits:
        return 1.0
    texte = normalize(reponse)
    return sum(any(normalize(v) in texte for v in variantes) for variantes in faits) / len(faits)


def verifier_citations(answer: Answer, corpus_ids: set[str], contexte_ids: Sequence[str]) -> dict:
    """Citations inventées (absentes du corpus), hors contexte (pas fournies au LLM), ou de l'autre pays."""
    cites = answer.toutes_les_citations()
    contexte = set(contexte_ids)
    return {
        "inconnues": [c for c in cites if c not in corpus_ids],
        "hors_contexte": [c for c in cites if c in corpus_ids and c not in contexte],
        "autre_pays": [c for c in cites if answer.pays and pays_du_passage(c) != answer.pays],
    }


def mauvaise_juridiction(answer: Answer, q: QuestionRef) -> bool:
    """La faute éliminatoire : répondre pour le mauvais pays, ou citer un texte de l'autre pays."""
    if answer.comportement not in ("repondre", "renvoyer") or q.pays is None:
        return False
    return answer.pays != q.pays or any(pays_du_passage(c) != q.pays for c in answer.toutes_les_citations())


def noter_reponse(q: QuestionRef, answer: Answer, corpus_ids: set[str], contexte_ids: Sequence[str]) -> dict:
    """Une question, une réponse -> une ligne de notation."""
    cit = verifier_citations(answer, corpus_ids, contexte_ids)
    cites_unites = {unite_du_passage(c) for c in answer.toutes_les_citations()}
    return {
        "question_id": q.id,
        "comportement_ok": answer.comportement == q.comportement_attendu,
        "faits": faits_presents(answer.reponse, q.faits_cles) if q.comportement_attendu == "repondre" else None,
        "cite_une_unite_attendue": bool(cites_unites & set(q.unites_attendues)) if q.unites_attendues else None,
        "citations_inconnues": len(cit["inconnues"]),
        "citations_hors_contexte": len(cit["hors_contexte"]),
        "mauvaise_juridiction": mauvaise_juridiction(answer, q),
    }


def taux_non_appuyees(jugements: list[dict]) -> float:
    """Part des affirmations non appuyées par un passage cité, d'après le LLM juge (phase 5).
    Chaque jugement : {"affirmations": [{"texte": …, "appuyee": bool}, …]}."""
    affirmations = [a for j in jugements for a in j.get("affirmations", [])]
    if not affirmations:
        return 0.0
    return sum(not a["appuyee"] for a in affirmations) / len(affirmations)


# ---------- Résumés ----------

def latence(secondes: Sequence[float]) -> dict:
    s = np.asarray(secondes, dtype=float)
    return {"mediane_s": float(np.median(s)), "p95_s": float(np.percentile(s, 95))}


def bootstrap_ecart(a: Sequence[float], b: Sequence[float], n: int = 2000, seed: int = 42, niveau: float = 0.95) -> dict:
    """Écart moyen a − b, apparié par question, et son intervalle bootstrap (questions tirées avec remise).
    Si une question a plusieurs répétitions, passer leur moyenne : les répétitions restent ensemble."""
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if a.shape != b.shape or a.size == 0:
        raise ValueError("Il faut les mêmes questions, dans le même ordre, pour les deux systèmes.")
    d = a - b
    rng = np.random.default_rng(seed)
    tirages = d[rng.integers(0, d.size, size=(n, d.size))].mean(axis=1)
    alpha = (1 - niveau) / 2
    return {"ecart": float(d.mean()), "bas": float(np.quantile(tirages, alpha)), "haut": float(np.quantile(tirages, 1 - alpha))}
