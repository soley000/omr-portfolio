"""Lecture des fiches pratiques Service-Public (fichiers F*.xml) vers une table, une ligne par fiche.

Constats du notebook 01 (29/10/2026) :
- chaque fiche porte identifiant, adresse publique, dates, thème, dossier et références ;
- contenu et navigation sont mêlés dans le même fichier : on sépare les deux ;
- le schéma peut gagner des champs à tout moment : on ignore ce qu'on ne connaît pas.
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd
from lxml import etree

_PARSER = etree.XMLParser(recover=True, resolve_entities=False, no_network=True, huge_tree=True)
DC = "{http://purl.org/dc/elements/1.1/}"

# Balises de contenu (ce qui répond à la question). Tout le reste est navigation ou métadonnée.
CONTENT_TAGS = ("Introduction", "Texte", "ListeSituations", "Avertissement")
COLUMNS = [
    "id", "type", "titre", "description", "theme_id", "theme", "sous_theme",
    "dossier_id", "dossier", "date_modif", "date_modif_importante", "url",
    "audience", "sources", "nb_situations", "nb_questionnaires", "nb_caracteres_contenu", "fichier",
]


def _text(el) -> str:
    """Texte d'un élément et de ses descendants, espaces normalisés."""
    if el is None:
        return ""
    return re.sub(r"\s+", " ", "".join(el.itertext())).strip()


def _first(root, path: str) -> str:
    el = root.find(path)
    return _text(el)


def _date(value: str | None) -> str | None:
    """Garde AAAA-MM-JJ dans 'modified 2025-03-12' ou '2022-01-15T00:00:00'."""
    if not value:
        return None
    m = re.search(r"\d{4}-\d{2}-\d{2}", value)
    return m.group(0) if m else None


def content_text(root) -> str:
    """Texte des seules balises de contenu, enfants directs de la racine, dans l'ordre du fichier."""
    parts = [_text(c) for c in root if isinstance(c.tag, str) and c.tag in CONTENT_TAGS]
    return "\n".join(p for p in parts if p)


def parse_fiche(path: str | Path) -> dict:
    """Une fiche XML -> un dictionnaire (colonnes COLUMNS)."""
    path = Path(path)
    root = etree.parse(str(path), _PARSER).getroot()
    theme = root.find("Theme")
    dossier = root.find("DossierPere")
    contenu = content_text(root)
    return {
        "id": root.get("ID") or path.stem,
        "type": root.get("type"),
        "titre": _first(root, f"{DC}title"),
        "description": _first(root, f"{DC}description"),
        "theme_id": theme.get("ID") if theme is not None else None,
        "theme": _first(root, "Theme/Titre") or _first(root, f"{DC}subject"),
        "sous_theme": _first(root, "SousThemePere"),
        "dossier_id": dossier.get("ID") if dossier is not None else None,
        "dossier": _first(root, "DossierPere/Titre"),
        "date_modif": _date(_first(root, f"{DC}date")),
        "date_modif_importante": _date(root.get("dateDerniereModificationImportante")),
        "url": root.get("spUrl"),
        "audience": _first(root, "Audience"),
        "sources": " | ".join(_text(s) for s in root.findall(f"{DC}source") if _text(s)),
        "nb_situations": len(root.findall(".//Situation")),
        "nb_questionnaires": len(root.findall("Questionnaire")),
        "nb_caracteres_contenu": len(contenu),
        "fichier": path.name,
    }


def fiches_table(folder: str | Path, pattern: str = "F*.xml") -> pd.DataFrame:
    """Toutes les fiches F du dossier extrait -> DataFrame trié par identifiant."""
    rows = [parse_fiche(p) for p in sorted(Path(folder).glob(pattern))]
    df = pd.DataFrame(rows, columns=COLUMNS)
    for col in ("date_modif", "date_modif_importante"):
        df[col] = pd.to_datetime(df[col], errors="coerce")
    return df.sort_values("id").reset_index(drop=True)
