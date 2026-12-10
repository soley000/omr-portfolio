"""Découpage des fiches Service-Public en passages, prêts pour la recherche.

Constats de l'échantillon de fiches réelles (19/11/2026) :
- le contenu est rangé en situations (onglets), chapitres, sous-chapitres, et « cas » imbriqués (BlocCas/Cas) ;
- des fragments ne valent que pour certaines réponses au questionnaire de la fiche (FragmentConditionne) ;
- les titres de cas existent en double (Titre et TitreRiche) ;
- des encadrés (Attention, À noter, À savoir), tableaux, listes, et « où s'adresser » se mêlent au texte.

Règles :
1. Un passage = un chapitre d'une situation (ou le texte hors chapitre), avec son chemin
   (titre de la fiche › situation › chapitre) écrit en tête : le passage reste compréhensible seul.
2. Les cas et les conditions restent écrits dans le texte ([Cas : …], [Si : …]) : une règle ne perd jamais son cas.
3. Un chapitre trop long est coupé par sous-chapitre puis par cas, puis par lignes ; chaque morceau garde son chemin.
   La limite de taille porte sur le passage complet, en-tête compris (sauf une ligne isolée plus longue que la limite).
4. Seul le contenu est gardé : la navigation (voir aussi, fiches voisines, fil d'Ariane) ne l'est jamais.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd
from lxml import etree

_PARSER = etree.XMLParser(recover=True, resolve_entities=False, no_network=True, huge_tree=True)
DC = "{http://purl.org/dc/elements/1.1/}"

ENCADRES = {"Attention": "Attention", "ANoter": "À noter", "ASavoir": "À savoir", "Rappel": "Rappel", "Exemple": "Exemple"}
IGNORES = {"Condition", "TitreRiche", "Credits", "PivotLocal", "RessourceWeb", "Source", "Colonne", "SiSelectionne"}
PASSAGE_COLUMNS = [
    "passage_id", "fiche_id", "pays", "rang", "situation", "chapitre", "sous_chemin", "en_tete", "contenu", "texte",
    "nb_caracteres", "titre_fiche", "type", "theme", "sous_theme", "dossier", "date_modif", "url",
]


def _clean(s: str | None) -> str:
    return re.sub(r"\s+", " ", s or "").strip()


def _text(el) -> str:
    return _clean("".join(el.itertext())) if el is not None else ""


def _title(el) -> str:
    """Titre direct d'un élément (Titre, sinon TitreRiche)."""
    for tag in ("Titre", "TitreRiche"):
        t = el.find(tag)
        if t is not None and _text(t):
            return _text(t)
    return ""


def questionnaire_labels(root) -> dict[str, str]:
    """Variable du questionnaire -> phrase de la situation (« Vous louez le logement »)."""
    labels = {}
    for choix in root.iter("Choix"):
        label = _text(choix.find("IntituleSiSelectionne")) or _text(choix.find("Titre"))
        for v in choix.iterfind("SiSelectionne/affecteVrai"):
            if v.get("var"):
                labels[v.get("var")] = label
    return labels


def _condition(el, labels: dict[str, str]) -> str:
    cond = el.find("Condition")
    if cond is None:
        return ""
    parts = []
    for c in cond.iter():
        var = c.get("var")
        if not var:
            continue
        label = labels.get(var, var)
        parts.append(("sauf si " if c.tag == "estFaux" else "") + label)
    return " et ".join(parts)


@dataclass
class _Ctx:
    labels: dict[str, str] = field(default_factory=dict)


def render(el, ctx: _Ctx, depth: int = 0) -> list[str]:
    """Élément de contenu -> lignes de texte lisibles, structure conservée par des marqueurs."""
    tag = el.tag if isinstance(el.tag, str) else ""
    if not tag or tag in IGNORES:
        return []
    if tag == "Paragraphe":
        t = _text(el)
        return [t] if t else []
    if tag == "Liste":
        out = []
        for item in el.iterfind("Item"):
            sub = [l for c in item for l in render(c, ctx, depth + 1)]
            if sub:
                out.append("  " * depth + "- " + sub[0])
                out.extend("  " * (depth + 1) + l for l in sub[1:])
        return out
    if tag == "Tableau":
        out = [_title(el)] if _title(el) else []
        for row in el.iterfind("Rangée"):
            cells = [_text(c) for c in row.iterfind("Cellule")]
            if any(cells):
                out.append(" | ".join(cells))
        return out
    if tag == "BlocCas":
        out = []
        for cas in el.iterfind("Cas"):
            out.append(f"[Cas : {_title(cas)}]")
            out.extend(l for c in cas if c.tag not in ("Titre", "TitreRiche") for l in render(c, ctx, depth))
        return out
    if tag == "FragmentConditionne":
        body = [l for c in el for l in render(c, ctx, depth)]
        cond = _condition(el, ctx.labels)
        return ([f"[Si : {cond}]"] if cond and body else []) + body
    if tag in ENCADRES:
        body = [l for c in el if c.tag != "Titre" for l in render(c, ctx, depth)]
        return [f"{ENCADRES[tag]} : " + body[0]] + body[1:] if body else []
    if tag in ("OuSAdresser", "ServiceEnLigne"):
        label = "Où s'adresser" if tag == "OuSAdresser" else "Service en ligne"
        return [f"{label} : {_title(el)}"] if _title(el) else []
    if tag in ("Titre", "TitreFlottant"):
        t = _text(el)
        return [t] if t else []
    # Tout autre élément (Chapitre, SousChapitre, Complement, Texte, balise inconnue…) : ses enfants, dans l'ordre.
    return [l for c in el for l in render(c, ctx, depth)]


def _units(chapitre, ctx: _Ctx) -> list[tuple[str, list[str]]]:
    """Découpe un chapitre en unités (sous-chemin, lignes) aux frontières naturelles : sous-chapitres, cas."""
    units: list[tuple[str, list[str]]] = []
    current: list[str] = []
    for c in chapitre:
        if not isinstance(c.tag, str) or c.tag == "Titre":
            continue
        if c.tag == "SousChapitre":
            if current:
                units.append(("", current)); current = []
            units.append((_title(c), [l for x in c if x.tag != "Titre" for l in render(x, ctx)]))
        elif c.tag == "BlocCas":
            if current:
                units.append(("", current)); current = []
            for cas in c.iterfind("Cas"):
                units.append((f"Cas : {_title(cas)}", [l for x in cas if x.tag not in ("Titre", "TitreRiche") for l in render(x, ctx)]))
        else:
            current.extend(render(c, ctx))
    if current:
        units.append(("", current))
    return [(p, ls) for p, ls in units if ls]


def _split_lines(lines: list[str], max_chars: int) -> list[list[str]]:
    """Regroupe des lignes en morceaux d'au plus max_chars (une ligne trop longue reste seule)."""
    parts, cur, size = [], [], 0
    for l in lines:
        if cur and size + len(l) + 1 > max_chars:
            parts.append(cur); cur, size = [], 0
        cur.append(l); size += len(l) + 1
    if cur:
        parts.append(cur)
    return parts


def _sections(texte, ctx: _Ctx) -> list[tuple[str, object]]:
    """Un bloc Texte -> sections (titre du chapitre, élément). Le texte hors chapitre forme une section sans titre."""
    out, loose = [], []
    for c in texte:
        if not isinstance(c.tag, str):
            continue
        if c.tag == "Chapitre":
            if loose:
                out.append(("", loose)); loose = []
            out.append((_title(c), c))
        else:
            loose.append(c)
    if loose:
        out.append(("", loose))
    return out


def _section_lines(elem, ctx: _Ctx) -> list[str]:
    if isinstance(elem, list):
        return [l for c in elem for l in render(c, ctx)]
    return [l for c in elem if c.tag != "Titre" for l in render(c, ctx)]


def _size(lines: list[str]) -> int:
    return sum(len(l) + 1 for l in lines)


def _merge_short(pieces: list[tuple[str, list[str], int]], min_chars: int) -> list[tuple[str, list[str]]]:
    """Un morceau trop court (souvent la phrase qui annonce une liste de cas) est collé au morceau suivant,
    seulement si le résultat tient dans le budget du morceau suivant."""
    out: list[tuple[str, list[str]]] = []
    carry: list[str] = []
    for i, (sous, lines, budget) in enumerate(pieces):
        if carry and _size(carry) + _size(lines) <= budget:
            lines = carry + lines
        elif carry:
            out.append(carry_piece)
        carry = []
        if i < len(pieces) - 1 and _size(lines) < min_chars:
            carry, carry_piece = lines, (sous, lines)
            continue
        out.append((sous, lines))
    return out


def fiche_passages(path: str | Path, max_chars: int = 2000, min_chars: int = 300) -> list[dict]:
    """Une fiche XML -> liste de passages (dictionnaires, colonnes PASSAGE_COLUMNS)."""
    root = etree.parse(str(path), _PARSER).getroot()
    ctx = _Ctx(labels=questionnaire_labels(root))
    meta = {
        "fiche_id": root.get("ID") or Path(path).stem,
        "pays": "FR",
        "titre_fiche": _text(root.find(f"{DC}title")),
        "type": root.get("type"),
        "theme": _text(root.find("Theme/Titre")),
        "sous_theme": _text(root.find("SousThemePere")),
        "dossier": _text(root.find("DossierPere/Titre")),
        "date_modif": (re.search(r"\d{4}-\d{2}-\d{2}", _text(root.find(f"{DC}date"))) or [None])[0],
        "url": root.get("spUrl"),
    }

    # (situation, chapitre, élément) dans l'ordre du fichier
    blocs: list[tuple[str, str, object]] = []
    for c in root:
        if not isinstance(c.tag, str):
            continue
        if c.tag == "Introduction":
            blocs.append(("", "Introduction", list(c)))
        elif c.tag == "Texte":
            blocs += [("", t, e) for t, e in _sections(c, ctx)]
        elif c.tag == "Avertissement":
            blocs.append(("", "Avertissement", [c]))
        elif c.tag == "ListeSituations":
            for sit in c.iterfind("Situation"):
                titre_sit = _title(sit)
                for t in sit.iterfind("Texte"):
                    blocs += [(titre_sit, ch, e) for ch, e in _sections(t, ctx)]

    def budget(situation: str, chapitre: str, sous: str) -> int:
        """Place laissée au contenu une fois l'en-tête écrit (avec la marge de « (suite) »)."""
        chemin = " › ".join(x for x in (meta["titre_fiche"], situation, chapitre, sous) if x)
        return max(max_chars - len(chemin) - len(" (suite)") - 1, max_chars // 4)  # plancher : en-tête très long

    passages = []
    for situation, chapitre, elem in blocs:
        lines = _section_lines(elem, ctx)
        if not lines:
            continue
        b = budget(situation, chapitre, "")
        if _size(lines) <= b or isinstance(elem, list):
            pieces = [("", part, b) for part in _split_lines(lines, b)]
        else:
            pieces = []
            for sous, ulines in _units(elem, ctx):
                bu = budget(situation, chapitre, sous)
                pieces += [(sous, part, bu) for part in _split_lines(ulines, bu)]
        pieces = _merge_short(pieces, min_chars)
        seen: dict[str, int] = {}
        for sous, part in pieces:
            seen[sous] = seen.get(sous, 0) + 1
            chemin = [meta["titre_fiche"], situation, chapitre, sous]
            en_tete = " › ".join(x for x in chemin if x) + (" (suite)" if seen[sous] > 1 else "")
            contenu = "\n".join(part)
            passages.append({
                **meta, "situation": situation, "chapitre": chapitre, "sous_chemin": sous,
                "en_tete": en_tete, "contenu": contenu, "texte": en_tete + "\n" + contenu,
            })
    for i, p in enumerate(passages):
        p["rang"] = i
        p["passage_id"] = f"{meta['fiche_id']}#{i:03d}"
        p["nb_caracteres"] = len(p["texte"])
    return passages


def select_fiches(fiches: pd.DataFrame, scope: dict) -> pd.DataFrame:
    """Périmètre indexé (config.yaml, index_scope). 'all_with_content' : option A ; 'themes' : option B."""
    keep = fiches["nb_caracteres_contenu"] > 0
    if scope.get("mode", "all_with_content") == "themes":
        keep &= fiches["theme"].isin(scope["themes"])
    elif scope.get("mode") != "all_with_content":
        raise ValueError(f"index_scope.mode inconnu : {scope.get('mode')}")
    return fiches.loc[keep]


def passages_table(folder: str | Path, fiche_ids, max_chars: int = 2000, min_chars: int = 300) -> pd.DataFrame:
    """Passages de toutes les fiches demandées, dans l'ordre des identifiants."""
    folder = Path(folder)
    rows = [p for fid in sorted(fiche_ids) for p in fiche_passages(folder / f"{fid}.xml", max_chars, min_chars)]
    df = pd.DataFrame(rows, columns=PASSAGE_COLUMNS)
    df["date_modif"] = pd.to_datetime(df["date_modif"], errors="coerce")
    return df
