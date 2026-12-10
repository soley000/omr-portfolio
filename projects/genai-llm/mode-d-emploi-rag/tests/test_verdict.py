"""Tests du verdict final et de l'ouverture unique du test."""

import json
from types import SimpleNamespace

import pytest

from modedemploi.eval import passe
from modedemploi.eval.verdict import bootstrap_apparie, verdict

REGLE = {"gain_hit_rate_min_points": 10, "ic_exclut_zero": True, "mauvaise_juridiction_max": 0,
         "non_appuyees_max": 0.02, "comportements_corrects_min": 0.90, "latence_p95_max_s": 10}


def test_bootstrap_apparie():
    g, bas, haut = bootstrap_apparie([1, 1, 1, 1, 0], [0, 1, 0, 1, 0])
    assert g == pytest.approx(0.4) and bas <= g <= haut
    assert bootstrap_apparie([1, 0], [1, 0]) == (0.0, 0.0, 0.0)          # aucun écart : intervalle nul
    with pytest.raises(ValueError):
        bootstrap_apparie([1, 0], [1])


def test_verdict_les_cinq_criteres():
    t = verdict(REGLE, (0.15, 0.03, 0.27), 0, 0.014, 0.92, 8.2)
    assert list(t["atteint"]) == ["✅"] * 5
    t = verdict(REGLE, (0.12, -0.02, 0.25), 1, 0.03, 0.81, 10.9)       # IC qui touche 0 : gain non établi
    assert list(t["atteint"]) == ["❌"] * 5


def test_le_test_ne_s_ouvre_qu_une_fois(tmp_path, monkeypatch):
    cfg = {"paths": {"data_dir": str(tmp_path)}}
    monkeypatch.setattr(passe, "data_dir", lambda c: tmp_path)
    passe.ouvrir_test(cfg, "rag", "flash_lite")
    with pytest.raises(PermissionError, match="déjà ouvert"):
        passe.ouvrir_test(cfg, "rag", "flash_lite")
    passe.ouvrir_test(cfg, "rag", "flash_lite", reprise=True)            # reprise d'une passe coupée : permise et notée
    passe.ouvrir_test(cfg, "bm25_llm_v2", "flash_lite")                   # un autre système : sa propre ouverture
    o = json.loads((tmp_path / "runs" / "ouvertures_test.json").read_text(encoding="utf-8"))
    assert [(x["systeme"], x["reprise"]) for x in o] == [("rag", False), ("rag", True), ("bm25_llm_v2", False)]


def test_lancer_refuse_le_test_sans_drapeau():
    with pytest.raises(PermissionError):
        passe.lancer("rag", cfg={"llm": {"champion": "x"}}, client=SimpleNamespace(), split="test")


def test_noms_des_fichiers_du_dev_inchanges(tmp_path, monkeypatch):
    from modedemploi.eval.juge import chemin_jugements
    monkeypatch.setattr(passe, "data_dir", lambda c: tmp_path)
    assert passe.chemin_sortie({}, "rag", "flash_lite").name == "rag_flash_lite_dev.jsonl"
    assert chemin_jugements({}, "rag", "flash_lite", "gpt_oss").name == "juge_v2_gpt_oss_rag_flash_lite_dev.jsonl"
    assert chemin_jugements({}, "rag", "flash_lite", "gpt_oss", split="test").name == "juge_v2_gpt_oss_rag_flash_lite_test.jsonl"
