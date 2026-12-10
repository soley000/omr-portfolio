"""Tests du jeu d'évaluation (phase 3) : lecture, contrôles, gel."""

import pandas as pd
import pytest
import yaml

from modedemploi.config import load_config
from modedemploi.eval import jeu


def test_le_jeu_du_depot_est_valide_et_equilibre():
    cfg = load_config()
    qs = jeu.charger(jeu.chemin_jeu(cfg))
    df = jeu.tableau(qs)
    assert df["id"].is_unique and len(df) >= 60
    for split in ("dev", "test"):
        part = df[df["split"] == split]
        assert {"FR", "GA"} <= set(part["pays"].dropna())
        assert {"repondre", "renvoyer", "refuser", "preciser_pays"} <= set(part["comportement_attendu"])
    # au moins quatre pièges de juridiction, des deux côtés
    assert df["type"].map(lambda t: "J" in t).sum() >= 4


def test_doublon_refuse(tmp_path):
    q = {"id": "A", "split": "dev", "pays": "FR", "question": "?", "comportement_attendu": "refuser"}
    f = tmp_path / "q.yaml"
    f.write_text(yaml.safe_dump({"questions": [q, q]}), encoding="utf-8")
    with pytest.raises(ValueError):
        jeu.charger(f)


def test_gel(tmp_path):
    f = tmp_path / "q.yaml"
    f.write_text("questions: []\n", encoding="utf-8")
    cfg = {"evaluation": {"jeu": {"fichier": str(f), "sha256": ""}}}
    assert jeu.verifier_gel(cfg) is False                      # brouillon
    cfg["evaluation"]["jeu"]["sha256"] = jeu.empreinte(f)
    assert jeu.verifier_gel(cfg) is True                       # figé et intact
    f.write_text("questions: []\n# retouche\n", encoding="utf-8")
    with pytest.raises(ValueError):
        jeu.verifier_gel(cfg)                                  # modifié après le gel


def test_jeu_du_depot_fige_et_intact():
    """Tant que sha256 est vide, le jeu est un brouillon ; une fois rempli, toute retouche fait échouer ce test."""
    jeu.verifier_gel(load_config())


def test_controle_contre_corpus():
    from modedemploi.eval.questions import QuestionRef
    passages = pd.DataFrame({
        "passage_id": ["F1#000", "F1#001", "GA-CT-A001#000"],
        "pays": ["FR", "FR", "GA"],
        "texte": ["Période d'essai : 2 mois.", "Renouvelable une fois.", "Article premier."],
    })
    ok = QuestionRef(id="A", split="dev", pays="FR", question="?", comportement_attendu="repondre",
                     unites_attendues=["F1"], faits_cles=[["deux mois", "2 mois"]])
    fait_absent = ok.model_copy(update={"id": "B", "faits_cles": [["48 heures"]]})
    unite_absente = ok.model_copy(update={"id": "C", "unites_attendues": ["F9"]})
    autre_pays = ok.model_copy(update={"id": "D", "unites_attendues": ["GA-CT-A001"], "faits_cles": []})
    c = jeu.controler_contre_corpus([ok, fait_absent, unite_absente, autre_pays], passages).set_index("id")
    assert c.loc["A", "ok"]
    assert c.loc["B", "faits_introuvables"] == ["48 heures"]
    assert c.loc["C", "unites_absentes"] == ["F9"]
    assert c.loc["D", "unites_autre_pays"] == ["GA-CT-A001"]
