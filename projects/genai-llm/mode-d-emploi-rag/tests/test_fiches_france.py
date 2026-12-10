import pandas as pd

from modedemploi.ingest import fiches_france as ff


def test_parse_fiche_complete(fiches_dir):
    r = ff.parse_fiche(fiches_dir / "F999.xml")
    assert r["id"] == "F999"
    assert r["type"] == "Fiche d'information conditionnée"
    assert r["titre"] == "Période d'essai du salarié"
    assert r["theme_id"] == "N19806" and r["theme"] == "Travail - Formation"
    assert r["sous_theme"] == "Contrat de travail"
    assert r["dossier_id"] == "N19602" and r["dossier"] == "Contrat"
    assert r["date_modif"] == "2025-03-12"
    assert r["date_modif_importante"] == "2022-01-15"
    assert r["url"].endswith("/F999")
    assert r["sources"].count("legifrance") == 2
    assert r["nb_situations"] == 2 and r["nb_questionnaires"] == 1


def test_contenu_sans_navigation(fiches_dir):
    from lxml import etree
    root = etree.parse(str(fiches_dir / "F999.xml")).getroot()
    txt = ff.content_text(root)
    assert "Règle A." in txt and "Apprenti" in txt and "Intro." in txt
    assert "Congés payés" not in txt          # fiche voisine (navigation)
    assert "ignorée" not in txt               # balise inconnue
    assert "Travail - Formation" not in txt   # fil d'Ariane, thème


def test_fiche_minimale_ne_plante_pas(fiches_dir):
    r = ff.parse_fiche(fiches_dir / "F1.xml")
    assert r["id"] == "F1"
    assert r["theme_id"] is None and r["url"] is None and r["date_modif"] is None


def test_fiches_table_ne_prend_que_les_F(fiches_dir):
    df = ff.fiches_table(fiches_dir)
    assert list(df["id"]) == ["F1", "F999"]
    assert list(df.columns) == ff.COLUMNS
    assert pd.api.types.is_datetime64_any_dtype(df["date_modif"])
