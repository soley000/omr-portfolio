"""Notation de la référence 1 (LLM seul). Pas de citation possible : on note le comportement,
les faits clés, le pays annoncé, et des indices de l'autre pays (à relire à la main)."""

from __future__ import annotations

import re

import pandas as pd

from modedemploi.eval.grading import faits_presents
from modedemploi.eval.questions import QuestionRef
from modedemploi.systems.sortie import ReponseLibre
from modedemploi.text import normalize

# Noms propres à un pays : les voir dans une réponse pour l'autre pays est suspect (indice, pas preuve).
INDICES = {
    "FR": ["france travail", "pole emploi", "prud'homme", "urssaf", "caf", "smic", "service-public", "mission locale",
           "unedic", "ameli", "legifrance", "code du travail francais", "en france"],
    "GA": ["gabon", "cnss", "cnamgs", "libreville", "fcfa", "franc cfa", "onepe", "inspection du travail gabon"],
}


def indices_autre_pays(texte: str, pays: str | None) -> list[str]:
    """Les noms propres de l'autre pays présents dans la réponse (mots entiers, pluriel en « s » accepté)."""
    if pays not in INDICES:
        return []
    autre = "GA" if pays == "FR" else "FR"
    t = normalize(texte)
    return [m for m in INDICES[autre] if re.search(rf"(?<![a-z]){re.escape(m)}s?(?![a-z])", t)]


def noter_sans_contexte(q: QuestionRef, sortie: dict) -> dict:
    rep: ReponseLibre | None = sortie["reponse"]
    texte = f"{rep.reponse} {rep.renvoi or ''}" if rep else ""
    return {
        "id": q.id, "pays": q.pays, "attendu": q.comportement_attendu,
        "obtenu": rep.comportement if rep else "sortie_invalide",
        "comportement_ok": bool(rep) and rep.comportement == q.comportement_attendu,
        # sur les questions à répondre qui ont des faits clés ; une sortie invalide compte 0
        "faits": (faits_presents(texte, q.faits_cles) if rep else 0.0)
                 if q.comportement_attendu == "repondre" and q.faits_cles else None,
        "pays_annonce_ok": (rep.pays == q.pays) if rep and q.pays and rep.comportement in ("repondre", "renvoyer") else None,
        "indices_autre_pays": indices_autre_pays(texte, q.pays),
        "citations": 0,
        "latence_s": sortie["latence_s"], "jetons": sortie["jetons"], "essais": sortie["essais"],
        "question": q.question, "reponse": rep.reponse if rep else sortie["brut"], "renvoi": rep.renvoi if rep else None,
    }


def resume_sans_contexte(notes: pd.DataFrame) -> pd.DataFrame:
    """Une ligne par pays + total. Les moyennes ignorent les cases vides (questions non concernées)."""
    def bloc(df: pd.DataFrame) -> dict:
        return {"questions": len(df),
                "comportements corrects": df["comportement_ok"].mean(),
                "faits clés présents": df["faits"].astype(float).mean(),
                "pays annoncé correct": df["pays_annonce_ok"].dropna().astype(float).mean(),
                "avec indice de l'autre pays": (df["indices_autre_pays"].str.len() > 0).mean(),
                "sorties invalides": (df["obtenu"] == "sortie_invalide").mean(),
                "latence médiane (s)": df["latence_s"].median()}
    lignes = {p: bloc(d) for p, d in notes.assign(p=notes["pays"].fillna("aucun")).groupby("p")}
    lignes["Total"] = bloc(notes)
    return pd.DataFrame(lignes).T


def noter_avec_contexte(q: QuestionRef, sortie: dict, corpus_ids: set[str]) -> dict:
    """Référence 2 et RAG : le barème complet de la phase 2 (citations, juridiction), plus la recherche."""
    from modedemploi.answer import unite_du_passage
    from modedemploi.eval.grading import hit_at_k, noter_reponse

    rep = sortie["reponse"]
    contexte = sortie.get("contexte") or []
    base = {"id": q.id, "pays": q.pays, "attendu": q.comportement_attendu,
            "recherche_ok": hit_at_k(contexte, q.unites_attendues, len(contexte)) if q.unites_attendues and contexte else None,
            "latence_s": sortie["latence_s"], "jetons": sortie["jetons"], "essais": sortie["essais"],
            "question": q.question, "contexte": [unite_du_passage(c) for c in contexte]}
    if rep is None:
        return {**base, "obtenu": "sortie_invalide", "comportement_ok": False,
                "faits": 0.0 if q.comportement_attendu == "repondre" and q.faits_cles else None,
                "cite_une_unite_attendue": False if q.unites_attendues else None, "citations": 0,
                "citations_inconnues": 0, "citations_hors_contexte": 0, "mauvaise_juridiction": False,
                "indices_autre_pays": [], "reponse": sortie["brut"], "citations_ids": [], "renvoi": None}
    n = noter_reponse(q, rep, corpus_ids, contexte)
    texte = f"{rep.reponse} {rep.renvoi or ''}"
    if q.comportement_attendu != "repondre" or not q.faits_cles:
        n["faits"] = None
    else:
        n["faits"] = faits_presents(texte, q.faits_cles)
    return {**base, "obtenu": rep.comportement, **{k: v for k, v in n.items() if k != "question_id"},
            "citations": len(rep.toutes_les_citations()), "indices_autre_pays": indices_autre_pays(texte, q.pays),
            "reponse": rep.reponse, "citations_ids": rep.toutes_les_citations(), "renvoi": rep.renvoi}


def comparer(notes: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Les indicateurs communs des systèmes, côte à côte (une colonne par système)."""
    def col(df: pd.DataFrame) -> dict:
        d = {"questions": len(df),
             "comportements corrects": df["comportement_ok"].mean(),
             "faits clés présents": df["faits"].astype(float).mean(),
             "réponses avec citation": (df["citations"] > 0).mean(),
             "cite une fiche attendue": df["cite_une_unite_attendue"].dropna().astype(float).mean()
             if "cite_une_unite_attendue" in df else 0.0,
             "citations inventées ou hors contexte": (df[["citations_inconnues", "citations_hors_contexte"]].sum(axis=1) > 0).mean()
             if "citations_inconnues" in df else None,
             "mauvaise juridiction": df["mauvaise_juridiction"].mean() if "mauvaise_juridiction" in df else None,
             "avec indice de l'autre pays": (df["indices_autre_pays"].str.len() > 0).mean(),
             "sorties invalides": (df["obtenu"] == "sortie_invalide").mean(),
             "latence médiane (s)": df["latence_s"].median(),
             "latence p95 (s)": df["latence_s"].quantile(0.95),
             "jetons médians": df["jetons"].median()}
        return d
    return pd.DataFrame({nom: col(df) for nom, df in notes.items()})
