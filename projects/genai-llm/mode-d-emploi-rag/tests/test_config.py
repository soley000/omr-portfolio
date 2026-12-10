from pathlib import Path

from modedemploi import config


def test_config_charge_et_variable_d_environnement(monkeypatch, tmp_path):
    cfg = config.load_config()
    assert cfg["sources"]["france"]["attribution"] == "Service-Public.gouv.fr / DILA"
    monkeypatch.setenv(config.DATA_DIR_ENV, str(tmp_path))
    assert config.data_path(cfg, "raw_france") == tmp_path / "raw/france"
    monkeypatch.delenv(config.DATA_DIR_ENV)
    assert config.data_dir(cfg) == Path("C:/dev/mode-d-emploi-data")
