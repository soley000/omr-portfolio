"""Les données de la démo en ligne : passages France et Gabon + vecteurs d'embeddings.

En local, elles sont déjà dans le dossier de données : rien à faire.
En ligne (Streamlit Cloud), le dépôt GitHub ne contient pas de données : au premier démarrage, l'archive publiée
en release GitHub est téléchargée, son empreinte SHA-256 vérifiée, puis elle est décompressée.

Préparer l'archive (en local, une fois) :  python -m modedemploi.api.donnees
"""

from __future__ import annotations

import hashlib
import os
import shutil
import tempfile
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

import yaml

from modedemploi.config import PROJECT_ROOT, data_dir, data_path, load_config

MANIFESTE = PROJECT_ROOT / "configs" / "demo_donnees.yaml"
DEPOT = "soley000/omr-portfolio"


def fichiers_demo(cfg: dict) -> list[Path]:
    """Les fichiers lus par le service, en chemins absolus (les mêmes que charger_passages et embeddings.charger)."""
    from modedemploi.index.embeddings import dossier_vecteurs
    fr = sorted(data_path(cfg, "processed_france").glob("passages_*.parquet"))[-1]
    ga = sorted(data_path(cfg, "processed_gabon").glob("passages_*.parquet"))[-1]
    vec = dossier_vecteurs(cfg)
    return [fr, ga, vec / "vecteurs.npy", vec / "ids.parquet"]


def empreinte(chemin: Path) -> str:
    h = hashlib.sha256()
    with open(chemin, "rb") as f:
        for bloc in iter(lambda: f.read(1 << 20), b""):
            h.update(bloc)
    return h.hexdigest()


def deja_presentes(cfg: dict) -> bool:
    try:
        return all(p.exists() for p in fichiers_demo(cfg))
    except (IndexError, FileNotFoundError):      # aucun fichier de passages
        return False


def preparer(cfg: dict | None = None, manifeste: Path = MANIFESTE) -> dict:
    """S'assure que les données sont là ; renvoie la configuration à utiliser (dossier de données éventuellement changé)."""
    cfg = cfg or load_config()
    if deja_presentes(cfg):
        return cfg
    if not data_dir(cfg).exists():               # en ligne : le chemin Windows de config.yaml n'existe pas
        os.environ["MODEDEMPLOI_DATA_DIR"] = str(Path(tempfile.gettempdir()) / "mode-d-emploi-data")
        cfg = load_config()
        if deja_presentes(cfg):
            return cfg
    m = yaml.safe_load(manifeste.read_text(encoding="utf-8"))
    dossier = data_dir(cfg)
    dossier.mkdir(parents=True, exist_ok=True)
    archive = dossier / m["fichier"]
    with urllib.request.urlopen(m["url"], timeout=300) as r, open(archive, "wb") as f:
        shutil.copyfileobj(r, f)
    if empreinte(archive) != m["sha256"]:
        archive.unlink()
        raise RuntimeError("Archive de données altérée : empreinte SHA-256 différente du manifeste.")
    with zipfile.ZipFile(archive) as z:
        for nom in z.namelist():                 # extraction sûre : aucun chemin ne sort du dossier
            if nom.startswith("/") or ".." in Path(nom).parts:
                raise RuntimeError(f"Chemin refusé dans l'archive : {nom}")
        z.extractall(dossier)
    archive.unlink()
    return cfg


def creer_archive(cfg: dict | None = None, sortie: Path | None = None, manifeste: Path = MANIFESTE) -> dict:
    """Construit l'archive de la démo et écrit son manifeste (configs/demo_donnees.yaml)."""
    cfg = cfg or load_config()
    racine = data_dir(cfg)
    nom = f"demo_donnees_{date.today().isoformat()}.zip"
    sortie = sortie or racine / nom
    with zipfile.ZipFile(sortie, "w", zipfile.ZIP_DEFLATED) as z:
        for p in fichiers_demo(cfg):
            z.write(p, p.relative_to(racine).as_posix())
    tag = f"donnees-demo-{date.today().isoformat()}"
    m = {"fichier": nom, "tag": tag, "sha256": empreinte(sortie), "taille_mo": round(sortie.stat().st_size / 1024 ** 2, 1),
         "contenu": [p.relative_to(racine).as_posix() for p in fichiers_demo(cfg)],
         "url": f"https://github.com/{DEPOT}/releases/download/{tag}/{nom}",
         "licences": "Service-Public.gouv.fr / DILA (Licence Ouverte v2.0) ; Code du travail du Gabon, JO n°139"}
    manifeste.write_text("# Données de la démo en ligne (écrit par python -m modedemploi.api.donnees)\n"
                         + yaml.safe_dump(m, allow_unicode=True, sort_keys=False), encoding="utf-8")
    return {**m, "chemin": str(sortie)}


if __name__ == "__main__":
    m = creer_archive()
    print(f"Archive : {m['chemin']} ({m['taille_mo']} Mo)")
    print(f"SHA-256 : {m['sha256']}")
    print(f"Tag de la release à créer : {m['tag']}")
    print(f"Manifeste écrit : configs/demo_donnees.yaml")
