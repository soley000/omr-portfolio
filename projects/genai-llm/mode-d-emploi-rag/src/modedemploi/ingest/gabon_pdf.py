"""Code du travail du Gabon (loi n°022/2021, Journal officiel n°139 du 16 au 23 novembre 2021) : du PDF aux passages.

Constats du PDF réel (19/11/2026) :
- texte extractible (PDF produit depuis Word, pas un scan), mais mis en page sur deux colonnes :
  une extraction « page entière » mélange les colonnes ; on lit donc la colonne gauche puis la droite ;
- la décision de la Cour constitutionnelle (pages 1613-1619) précède la loi ; le texte publié de la loi
  intègre déjà ses reformulations (articles 134, 258, 294, 300, 309 vérifiés) : on n'indexe que la loi ;
- structure : TITRE > CHAPITRE > Section > Sous-section > intertitre « a) … » > Article ; titres parfois sur deux lignes,
  coquille « TITTRE VIII » dans le Journal officiel, deux « Sous-section 6 » dans la même section ;
- mots coupés en fin de ligne par un vrai trait d'union (« ci- / dessus ») ;
- la loi se termine par « Fait à Libreville, le 19 novembre 2021 ».

Un passage = un article (coupé par alinéas s'il est trop long), avec son chemin en tête :
« Code du travail du Gabon › Titre II : Du contrat de travail › … › Article 25 ».
"""

from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

from modedemploi.ingest.passages_france import PASSAGE_COLUMNS

RE_TITRE = re.compile(r"^TIT+RE\s+([IVXL]+)\s*:\s*(.*)$")
RE_CHAPITRE = re.compile(r"^CHAPITRE\s+([IVXL]+)\s*:\s*(.*)$")
RE_SECTION = re.compile(r"^Section\s+(\d+)\s*:\s*(.*)$")
RE_SOUS_SECTION = re.compile(r"^Sous-section\s+(\d+)\s*:\s*(.*)$")
# Intertitres lettrés sous une sous-section (8 dans la loi : « a) Du contrat journalier ou hebdomadaire »).
RE_PARAGRAPHE = re.compile(r"^([a-z])\)\s+(D(?:u|e|es)\s.*)$")
RE_ARTICLE = re.compile(r"^Article\s+(\d+)(er)?((?:-\d+)*)\s*:\s*(.*)$")
RE_FIN = re.compile(r"^Fait à Libreville")
RE_PUCE = re.compile(r"^(-|•|\d+\)|\d+°|[a-z]\))\s")
NIVEAUX = ("titre", "chapitre", "section", "sous_section", "paragraphe")


def extract_columns(pdf_path: str | Path, first_page: int, last_page: int,
                    top: float = 52, bottom_margin: float = 20) -> list[tuple[int, str]]:
    """Lignes (numéro de page du PDF, texte), colonne gauche puis colonne droite, en-tête de page retiré."""
    import pdfplumber  # import local : seul ce module en a besoin

    lines: list[tuple[int, str]] = []
    with pdfplumber.open(str(pdf_path)) as pdf:
        for n in range(first_page, last_page + 1):
            page = pdf.pages[n - 1]
            w, h = page.width, page.height
            for x0, x1 in ((0, w / 2), (w / 2, w)):
                text = page.crop((x0, top, x1, h - bottom_margin)).extract_text() or ""
                lines += [(n, l.strip()) for l in text.splitlines() if l.strip()]
    return lines


def _phrase(s: str) -> str:
    """'Titre II : DU CONTRAT DE TRAVAIL' -> 'Titre II : Du contrat de travail' (partie après « : » en capitales)."""
    s = re.sub(r"\s+", " ", s).strip()
    prefixe, sep, texte = s.partition(" : ")
    if not sep:
        prefixe, texte = "", s
    if texte and texte == texte.upper():
        texte = texte.lower()
        texte = texte[0].upper() + texte[1:]
    return f"{prefixe}{sep}{texte}"


def _join(lines: list[str]) -> list[str]:
    """Lignes coupées par la mise en page -> alinéas. Un trait d'union en fin de ligne colle les deux morceaux."""
    alineas: list[str] = []
    cur = ""
    for l in lines:
        nouvelle = not cur or RE_PUCE.match(l) or cur.rstrip().endswith((".", ":", ";"))
        if nouvelle and cur:
            alineas.append(cur)
            cur = ""
        if cur.endswith("-"):
            cur += l
        else:
            cur = (cur + " " + l).strip()
    if cur:
        alineas.append(cur)
    return alineas


def parse_code(lines: list[tuple[int, str]], page_offset: int) -> list[dict]:
    """Lignes du PDF -> articles, chacun avec son chemin (titre, chapitre, section, sous-section) et sa page au JO.

    La lecture commence au « TITRE I » et s'arrête à « Fait à Libreville ».
    """
    path = dict.fromkeys(NIVEAUX, "")
    articles: list[dict] = []
    current: dict | None = None
    started = False
    pending: str | None = None  # niveau dont le titre peut continuer sur la ligne suivante

    def close():
        if current is not None:
            current["alineas"] = _join(current.pop("lignes"))
            articles.append(current)

    for page, line in lines:
        if not started:
            if RE_TITRE.match(line):
                started = True
            else:
                continue
        if RE_FIN.match(line):
            break

        heading = None
        for niveau, rx, label in (("titre", RE_TITRE, "Titre"), ("chapitre", RE_CHAPITRE, "Chapitre"),
                                  ("section", RE_SECTION, "Section"), ("sous_section", RE_SOUS_SECTION, "Sous-section"),
                                  ("paragraphe", RE_PARAGRAPHE, "")):
            m = rx.match(line)
            if m:
                heading = (niveau, f"{label} {m.group(1)} : {m.group(2)}" if label else f"{m.group(1)}) {m.group(2)}")
                break
        if heading:
            niveau, texte = heading
            path[niveau] = texte
            for bas in NIVEAUX[NIVEAUX.index(niveau) + 1:]:
                path[bas] = ""
            pending = niveau
            continue

        m = RE_ARTICLE.match(line)
        if m:
            close()
            numero = m.group(1) + (m.group(3) or "")
            label = f"Article {m.group(1)}{'er' if m.group(2) else ''}{m.group(3) or ''}"
            current = {"numero": numero, "label": label, "page_jo": page + page_offset,
                       **{k: _phrase(v) for k, v in path.items()}, "lignes": [m.group(4)] if m.group(4) else []}
            pending = None
            continue

        if pending:
            # suite d'un titre : capitales pour TITRE / CHAPITRE, minuscule initiale pour Section / Sous-section
            suite = line == line.upper() if pending in ("titre", "chapitre") else line[:1].islower()
            if suite:
                path[pending] = f"{path[pending]} {line}"
                continue
            pending = None
        if current is not None:
            current["lignes"].append(line)
    close()
    for a in articles:
        a.update({k: _phrase(a[k]) for k in NIVEAUX})
    return articles


def article_passages(articles: list[dict], source: dict, max_chars: int = 2000) -> list[dict]:
    """Articles -> passages au même format que la France (colonnes PASSAGE_COLUMNS, plus page_jo)."""
    nom = source.get("short_name", "Code du travail du Gabon")
    rows = []
    for a in articles:
        if not a["alineas"]:
            continue
        chemin = [nom] + [a[k] for k in NIVEAUX if a[k]] + [a["label"]]
        base = " › ".join(chemin)
        budget = max(max_chars - len(base) - len(" (suite)") - 1, max_chars // 4)
        parts, cur, size = [], [], 0
        for al in a["alineas"]:
            if cur and size + len(al) + 1 > budget:
                parts.append(cur); cur, size = [], 0
            cur.append(al); size += len(al) + 1
        if cur:
            parts.append(cur)
        num = a["numero"].split("-")
        fiche_id = "GA-CT-A" + f"{int(num[0]):03d}" + "".join(f"-{x}" for x in num[1:])
        for i, part in enumerate(parts):
            en_tete = base + (" (suite)" if i else "")
            contenu = "\n".join(part)
            rows.append({
                "fiche_id": fiche_id, "pays": "GA", "situation": "", "chapitre": a["label"],
                "sous_chemin": " › ".join(a[k] for k in ("section", "sous_section", "paragraphe") if a[k]),
                "en_tete": en_tete, "contenu": contenu, "texte": en_tete + "\n" + contenu,
                "titre_fiche": f"{nom}, {a['label'].lower()}", "type": "Article de loi",
                "theme": a["titre"], "sous_theme": a["chapitre"], "dossier": a["section"],
                "date_modif": source.get("date_texte"), "url": source.get("consultation_url"),
                "page_jo": a["page_jo"], "rang": i,
            })
    for r in rows:
        r["passage_id"] = f"{r['fiche_id']}#{r['rang']:03d}"
        r["nb_caracteres"] = len(r["texte"])
    df = pd.DataFrame(rows, columns=PASSAGE_COLUMNS + ["page_jo"])
    df["date_modif"] = pd.to_datetime(df["date_modif"], errors="coerce")
    return df


def code_passages(pdf_path: str | Path, source: dict, max_chars: int = 2000) -> tuple[list[dict], pd.DataFrame]:
    """Chaîne complète : PDF -> articles -> passages."""
    lines = extract_columns(pdf_path, source["first_pdf_page"], source["last_pdf_page"])
    articles = parse_code(lines, source["jo_page_offset"])
    return articles, article_passages(articles, source, max_chars)
