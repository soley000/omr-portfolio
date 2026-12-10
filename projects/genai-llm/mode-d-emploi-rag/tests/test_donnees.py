"""Archive des données de la démo : construite, publiée (ici en fichier local), téléchargée et vérifiée."""

import copy

import numpy as np
import pandas as pd
import pytest
import yaml

from modedemploi.api import donnees
from modedemploi.config import load_config


def _cfg(dossier):
    cfg = copy.deepcopy(load_config())
    cfg["paths"]["data_dir"] = str(dossier)
    return cfg


def _fausses_donnees(racine, cfg):
    for cle, pays in (("processed_france", "FR"), ("processed_gabon", "GA")):
        d = racine / cfg["paths"][cle]
        d.mkdir(parents=True)
        pd.DataFrame({"passage_id": [f"{pays}#0"], "pays": [pays], "texte": ["t"]}).to_parquet(d / "passages_2026-01-01.parquet")
    from modedemploi.index.embeddings import dossier_vecteurs
    v = dossier_vecteurs(cfg)
    v.mkdir(parents=True)
    np.save(v / "vecteurs.npy", np.zeros((2, 4), dtype=np.float32))
    pd.DataFrame({"passage_id": ["FR#0", "GA#0"]}).to_parquet(v / "ids.parquet")


@pytest.fixture
def publiee(tmp_path, monkeypatch):
    monkeypatch.delenv("MODEDEMPLOI_DATA_DIR", raising=False)
    source = tmp_path / "source"
    cfg_source = _cfg(source)
    _fausses_donnees(source, cfg_source)
    manifeste = tmp_path / "demo_donnees.yaml"
    m = donnees.creer_archive(cfg_source, tmp_path / "demo.zip", manifeste)
    m["url"] = (tmp_path / "demo.zip").as_uri()              # la « release » est un fichier local
    manifeste.write_text(yaml.safe_dump(m), encoding="utf-8")
    cible = tmp_path / "cible"
    cible.mkdir()
    return _cfg(cible), manifeste, m


def test_telechargement_et_extraction(publiee):
    cfg, manifeste, m = publiee
    assert not donnees.deja_presentes(cfg)
    donnees.preparer(cfg, manifeste)
    assert donnees.deja_presentes(cfg) and len(m["contenu"]) == 4


def test_archive_alteree_refusee(publiee):
    cfg, manifeste, m = publiee
    manifeste.write_text(yaml.safe_dump({**m, "sha256": "0" * 64}), encoding="utf-8")
    with pytest.raises(RuntimeError, match="altérée"):
        donnees.preparer(cfg, manifeste)
    assert not donnees.deja_presentes(cfg)
