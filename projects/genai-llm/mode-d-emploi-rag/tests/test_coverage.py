import pandas as pd

from modedemploi.ingest import coverage
from modedemploi.text import normalize


def test_normalize():
    assert normalize("Arrêt maladie’") == "arret maladie'"
    assert normalize(None) == ""


def _fiches():
    return pd.DataFrame({
        "id": ["F1", "F2", "F3"],
        "titre": ["Période d'essai", "Aide au logement (APL)", "Taxe applicable aux terrains"],
        "description": ["CDD et CDI", None, "Règles"],
        "theme": ["Travail", "Logement", "Logement"],
    })


def test_keyword_hits_mot_entier_et_accents():
    kw = {"contrat": ["periode d'essai", "cdd"], "aides": ["apl"]}
    hits = coverage.keyword_hits(_fiches(), kw).set_index("mot")
    assert hits.loc["periode d'essai", "nb_fiches"] == 1
    assert hits.loc["cdd", "nb_fiches"] == 1
    assert hits.loc["apl", "nb_fiches"] == 1  # pas 'applicable'


def test_fiches_couvertes():
    kw = {"contrat": ["cdd"], "aides": ["apl", "essai"]}
    out = coverage.fiches_couvertes(_fiches(), kw).set_index("id")
    assert set(out.index) == {"F1", "F2"}
    assert out.loc["F1", "themes_projet"] == "contrat, aides"


def test_bug_du_29_10_debut_de_mot_introuvable():
    """'prud'hom' trouvait 0 fiche : la règle du mot entier interdit les débuts de mot.
    On cherche donc des mots complets (config.yaml utilise 'prud'hommes')."""
    df = pd.DataFrame({"id": ["F1"], "titre": ["Saisir le conseil de prud'hommes"], "description": [""], "theme": ["Justice"]})
    hits = coverage.keyword_hits(df, {"recours": ["prud'hom", "prud'hommes"]}).set_index("mot")
    assert hits.loc["prud'hom", "nb_fiches"] == 0
    assert hits.loc["prud'hommes", "nb_fiches"] == 1


def test_config_ne_contient_que_des_mots_complets():
    from modedemploi.config import load_config
    mots = [m for ms in load_config()["coverage_keywords"].values() for m in ms]
    assert "prud'hom" not in mots and "prud'hommes" in mots
