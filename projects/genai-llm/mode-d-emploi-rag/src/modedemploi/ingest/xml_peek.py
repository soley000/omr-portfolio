"""Premier regard sur la structure des fichiers XML, sans rien supposer de leur schéma.

But de l'étape 1.1 : découvrir les balises réellement présentes avant d'écrire le vrai parser.
"""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pandas as pd
from lxml import etree

_PARSER = etree.XMLParser(recover=True, resolve_entities=False, no_network=True, huge_tree=True)


def _local(tag) -> str:
    """Nom de balise sans espace de noms ({uri}Nom -> Nom)."""
    return etree.QName(tag).localname if isinstance(tag, str) else str(tag)


def root_summary(path: str | Path) -> dict:
    """Balise racine, ses attributs et la liste ordonnée de ses enfants directs."""
    root = etree.parse(str(path), _PARSER).getroot()
    if root is None:
        return {"fichier": Path(path).name, "racine": None, "attributs": {}, "enfants": []}
    return {
        "fichier": Path(path).name,
        "racine": _local(root.tag),
        "attributs": {_local(k): v for k, v in root.attrib.items()},
        "enfants": [_local(c.tag) for c in root if isinstance(c.tag, str)],
    }


def summarize_roots(folder: str | Path, pattern: str = "*.xml") -> pd.DataFrame:
    """Une ligne par fichier XML : racine, valeur de l'attribut 'type' s'il existe, nb d'enfants."""
    rows = []
    for p in sorted(Path(folder).rglob(pattern)):
        s = root_summary(p)
        rows.append({
            "fichier": s["fichier"],
            "racine": s["racine"],
            "type": s["attributs"].get("type"),
            "nb_attributs": len(s["attributs"]),
            "nb_enfants": len(s["enfants"]),
        })
    return pd.DataFrame(rows, columns=["fichier", "racine", "type", "nb_attributs", "nb_enfants"])


def child_tag_counts(folder: str | Path, files: list[str], pattern: str = "*.xml") -> pd.Series:
    """Fréquence des balises enfants directes sur une liste de fichiers (nom de fichier relatif)."""
    folder = Path(folder)
    c: Counter = Counter()
    for name in files:
        for p in folder.rglob(name):
            c.update(set(root_summary(p)["enfants"]))
    return pd.Series(c, name="nb_fichiers").sort_values(ascending=False)
