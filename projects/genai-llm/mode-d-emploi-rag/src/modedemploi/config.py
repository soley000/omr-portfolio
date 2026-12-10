"""Lecture de configs/config.yaml et résolution des chemins de données."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG = PROJECT_ROOT / "configs" / "config.yaml"
DATA_DIR_ENV = "MODEDEMPLOI_DATA_DIR"


def load_config(path: str | Path | None = None) -> dict[str, Any]:
    """Charge le fichier de configuration (UTF-8)."""
    path = Path(path) if path else DEFAULT_CONFIG
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def data_dir(cfg: dict[str, Any]) -> Path:
    """Dossier des données : variable d'environnement en priorité, sinon config.yaml."""
    env = os.environ.get(DATA_DIR_ENV)
    return Path(env) if env else Path(cfg["paths"]["data_dir"])


def data_path(cfg: dict[str, Any], key: str) -> Path:
    """Chemin absolu d'un sous-dossier déclaré dans paths (ex. 'raw_france')."""
    return data_dir(cfg) / cfg["paths"][key]
