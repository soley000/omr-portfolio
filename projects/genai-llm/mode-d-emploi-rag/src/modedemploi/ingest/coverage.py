"""Couverture des thèmes du projet : combien de fiches parlent de chaque sujet (titre + description)."""

from __future__ import annotations

import re

import pandas as pd

from modedemploi.text import normalize


def _pattern(word: str) -> re.Pattern:
    """Mot entier (évite 'apl' dans 'applicable')."""
    return re.compile(r"(?<![a-z])" + re.escape(normalize(word)) + r"(?![a-z])")


def keyword_hits(fiches: pd.DataFrame, keywords: dict[str, list[str]]) -> pd.DataFrame:
    """Une ligne par (thème du projet, mot) : nombre de fiches et trois exemples de titres."""
    haystack = (fiches["titre"].fillna("") + " " + fiches["description"].fillna("")).map(normalize)
    rows = []
    for theme, words in keywords.items():
        for w in words:
            mask = haystack.str.contains(_pattern(w))
            rows.append({
                "theme_projet": theme,
                "mot": w,
                "nb_fiches": int(mask.sum()),
                "exemples": " | ".join(fiches.loc[mask, "titre"].head(3)),
            })
    return pd.DataFrame(rows, columns=["theme_projet", "mot", "nb_fiches", "exemples"])


def fiches_couvertes(fiches: pd.DataFrame, keywords: dict[str, list[str]]) -> pd.DataFrame:
    """Une ligne par fiche touchée par au moins un mot, avec les thèmes du projet concernés."""
    haystack = (fiches["titre"].fillna("") + " " + fiches["description"].fillna("")).map(normalize)
    themes = pd.Series([[] for _ in range(len(fiches))], index=fiches.index)
    for theme, words in keywords.items():
        mask = pd.Series(False, index=fiches.index)
        for w in words:
            mask |= haystack.str.contains(_pattern(w))
        for i in fiches.index[mask]:
            themes[i].append(theme)
    out = fiches.loc[themes.map(len) > 0, ["id", "titre", "theme"]].copy()
    out["themes_projet"] = themes[themes.map(len) > 0].map(", ".join)
    return out
