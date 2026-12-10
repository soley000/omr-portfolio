"""Recueil vérifié d'un fichier source : format réel, empreinte, extraction sûre, inventaire, manifeste.

Leçon du 29/10/2026 : le fichier « .xml » de Service-Public est en réalité une archive ZIP.
On ne se fie donc jamais à l'extension : on lit les premiers octets (la « signature »).
"""

from __future__ import annotations

import hashlib
import json
import re
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath

import pandas as pd

SIGNATURES = {
    b"PK\x03\x04": "zip",
    b"%PDF": "pdf",
}
DATE_IN_NAME = re.compile(r"(\d{4}-\d{2}-\d{2})")


def detect_format(path: str | Path) -> str:
    """Format réel d'après les premiers octets : 'zip', 'pdf', 'xml' ou 'inconnu'."""
    with open(path, "rb") as f:
        head = f.read(64)
    for magic, fmt in SIGNATURES.items():
        if head.startswith(magic):
            return fmt
    text = head.lstrip(b"\xef\xbb\xbf").lstrip()  # BOM UTF-8 puis espaces
    if text.startswith(b"<"):
        return "xml"
    return "inconnu"


def sha256(path: str | Path, chunk: int = 1 << 20) -> str:
    """Empreinte SHA-256 du fichier (sert à savoir si deux téléchargements sont identiques)."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def date_from_name(path: str | Path) -> str:
    """Date AAAA-MM-JJ contenue dans le nom du fichier (convention de téléchargement)."""
    m = DATE_IN_NAME.search(Path(path).name)
    if not m:
        raise ValueError(f"Aucune date AAAA-MM-JJ dans le nom : {Path(path).name}")
    return m.group(1)


def latest_raw_file(folder: str | Path, prefix: str) -> Path:
    """Fichier brut le plus récent (d'après la date dans le nom) commençant par prefix."""
    files = [
        p for p in Path(folder).glob(f"{prefix}*")
        if p.is_file() and DATE_IN_NAME.search(p.name) and not p.name.endswith(".manifest.json")
    ]
    if not files:
        raise FileNotFoundError(f"Aucun fichier {prefix}* dans {folder}")
    return max(files, key=date_from_name)


def _safe_members(zf: zipfile.ZipFile) -> list[zipfile.ZipInfo]:
    """Refuse les chemins dangereux (absolus ou remontant avec '..')."""
    members = []
    for info in zf.infolist():
        p = PurePosixPath(info.filename.replace("\\", "/"))
        if p.is_absolute() or ".." in p.parts:
            raise ValueError(f"Chemin refusé dans l'archive : {info.filename}")
        members.append(info)
    return members


def extract_zip(archive: str | Path, dest: str | Path) -> int:
    """Extrait l'archive dans dest (créé). Refuse un dossier déjà rempli. Renvoie le nombre de fichiers."""
    dest = Path(dest)
    if dest.exists() and any(dest.iterdir()):
        raise FileExistsError(f"Le dossier n'est pas vide : {dest}")
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as zf:
        members = _safe_members(zf)
        zf.extractall(dest, members=members)
    return sum(1 for m in members if not m.is_dir())


def inventory(folder: str | Path) -> pd.DataFrame:
    """Une ligne par fichier : nom, préfixe (lettres du début, ex. 'F'), extension, taille."""
    rows = []
    for p in sorted(Path(folder).rglob("*")):
        if p.is_file():
            m = re.match(r"[A-Za-z]+", p.stem)
            rows.append({
                "fichier": p.relative_to(folder).as_posix(),
                "prefixe": m.group(0) if m else "",
                "extension": p.suffix.lower(),
                "taille_octets": p.stat().st_size,
            })
    return pd.DataFrame(rows, columns=["fichier", "prefixe", "extension", "taille_octets"])


def write_manifest(raw_file: str | Path, source: dict, n_files: int, out: str | Path | None = None) -> Path:
    """Écrit la carte d'identité du téléchargement (attribution exigée par la licence)."""
    raw_file = Path(raw_file)
    out = Path(out) if out else raw_file.with_name(raw_file.name + ".manifest.json")
    manifest = {
        "source": source.get("name"),
        "attribution": source.get("attribution"),
        "licence": source.get("licence"),
        "download_url": source.get("download_url"),
        "fichier": raw_file.name,
        "date_fichier": date_from_name(raw_file),
        "format_reel": detect_format(raw_file),
        "taille_octets": raw_file.stat().st_size,
        "sha256": sha256(raw_file),
        "nb_fichiers_extraits": n_files,
        "ecrit_le": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }
    out.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return out
