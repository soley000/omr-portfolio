"""Petits outils de texte partagés."""

from __future__ import annotations

import unicodedata


def normalize(s: str | None) -> str:
    """Minuscules, sans accents, apostrophes unifiées : 'Arrêt maladie’' -> "arret maladie'"."""
    if not s:
        return ""
    s = s.replace("’", "'").replace(" ", " ").lower()
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c))
