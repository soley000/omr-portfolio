"""Tests du découpage en passages, sur une fiche fabriquée qui reprend les structures vues dans l'échantillon réel."""

import pandas as pd
import pytest

from modedemploi.ingest import passages_france as pf

FICHE = """<?xml version="1.0" encoding="UTF-8"?>
<Publication xmlns:dc="http://purl.org/dc/elements/1.1/" ID="F500" type="Fiche d'information conditionnée"
  spUrl="https://www.service-public.gouv.fr/particuliers/vosdroits/F500">
  <dc:title>Rupture du contrat</dc:title>
  <dc:date>modified 2026-03-01</dc:date>
  <Theme ID="N19806"><Titre>Travail - Formation</Titre></Theme>
  <DossierPere ID="N1"><Titre>Contrat</Titre><Fiche ID="F777">Fiche voisine NAVIGATION</Fiche></DossierPere>
  <Introduction><Texte><Paragraphe>Introduction de la fiche.</Paragraphe></Texte></Introduction>
  <Questionnaire><Question><Titre><Paragraphe>Vous êtes</Paragraphe></Titre>
    <Choix><Titre><Paragraphe>Apprenti</Paragraphe></Titre>
      <IntituleSiSelectionne><Paragraphe>Vous êtes apprenti</Paragraphe></IntituleSiSelectionne>
      <SiSelectionne><affecteVrai var="T1"/><affecteFaux var="T2"/></SiSelectionne></Choix>
  </Question></Questionnaire>
  <ListeSituations affichage="onglet">
    <Situation><Titre> Secteur privé</Titre><Texte>
      <Chapitre><Titre><Paragraphe>Préavis</Paragraphe></Titre>
        <Paragraphe>Le préavis dépend de l'ancienneté.</Paragraphe>
        <Tableau><TitreRiche><Paragraphe>Durée du préavis</Paragraphe></TitreRiche>
          <Rangée type="header"><Cellule><Paragraphe>Ancienneté</Paragraphe></Cellule><Cellule><Paragraphe>Préavis</Paragraphe></Cellule></Rangée>
          <Rangée type="normal"><Cellule><Paragraphe>Moins de 6 mois</Paragraphe></Cellule><Cellule><Paragraphe>Convention</Paragraphe></Cellule></Rangée>
        </Tableau>
        <BlocCas affichage="onglet">
          <Cas><Titre> Démission</Titre><TitreRiche><Paragraphe>Démission</Paragraphe></TitreRiche><Paragraphe>Règle démission.</Paragraphe></Cas>
          <Cas><Titre> Licenciement</Titre><TitreRiche><Paragraphe>Licenciement</Paragraphe></TitreRiche><Paragraphe>Règle licenciement.</Paragraphe></Cas>
        </BlocCas>
        <FragmentConditionne><Condition><estVrai var="T1"/></Condition><Paragraphe>Règle propre aux apprentis.</Paragraphe></FragmentConditionne>
        <ANoter><Titre>À noter</Titre><Paragraphe>Un point important.</Paragraphe></ANoter>
        <OuSAdresser ID="R1"><Titre>Conseil de prud'hommes</Titre><PivotLocal>cph</PivotLocal></OuSAdresser>
        <Liste type="puce"><Item><Paragraphe>Premier point</Paragraphe></Item><Item><Paragraphe>Second point</Paragraphe></Item></Liste>
        <BaliseInconnue2027><Paragraphe>Texte d'une balise inconnue.</Paragraphe></BaliseInconnue2027>
      </Chapitre>
    </Texte></Situation>
    <Situation><Titre> Secteur public</Titre><Texte><Paragraphe>Règle du public.</Paragraphe></Texte></Situation>
  </ListeSituations>
  <VoirAussi><Dossier ID="N9">Voir aussi NAVIGATION</Dossier></VoirAussi>
  <QuiPeutMAider><OuSAdresser><Titre>Annuaire NAVIGATION</Titre></OuSAdresser></QuiPeutMAider>
</Publication>
"""


@pytest.fixture
def fiche(tmp_path):
    p = tmp_path / "F500.xml"
    p.write_text(FICHE, encoding="utf-8")
    return p


def test_un_passage_par_section_avec_chemin(fiche):
    ps = pf.fiche_passages(fiche, min_chars=0)
    assert [p["en_tete"] for p in ps] == [
        "Rupture du contrat › Introduction",
        "Rupture du contrat › Secteur privé › Préavis",
        "Rupture du contrat › Secteur public",
    ]
    assert ps[1]["texte"].startswith("Rupture du contrat › Secteur privé › Préavis\n")
    assert ps[1]["situation"] == "Secteur privé" and ps[1]["chapitre"] == "Préavis"


def test_identifiants_et_metadonnees(fiche):
    ps = pf.fiche_passages(fiche, min_chars=0)
    assert [p["passage_id"] for p in ps] == ["F500#000", "F500#001", "F500#002"]
    assert all(p["pays"] == "FR" and p["theme"] == "Travail - Formation" for p in ps)
    assert ps[0]["url"].endswith("/F500") and ps[0]["date_modif"] == "2026-03-01"
    assert ps[0]["nb_caracteres"] == len(ps[0]["texte"])


def test_rendu_des_structures(fiche):
    c = pf.fiche_passages(fiche, min_chars=0)[1]["contenu"]
    assert "Ancienneté | Préavis" in c and "Moins de 6 mois | Convention" in c
    assert "[Cas : Démission]" in c and "Règle démission." in c
    assert c.count("Démission") == 1                      # Titre et TitreRiche : pas de doublon
    assert "[Si : Vous êtes apprenti]" in c                # condition traduite en phrase
    assert "À noter : Un point important." in c
    assert "Où s'adresser : Conseil de prud'hommes" in c
    assert "- Premier point" in c
    assert "Texte d'une balise inconnue." in c             # balise inconnue : contenu gardé


def test_aucune_navigation(fiche):
    tout = " ".join(p["texte"] for p in pf.fiche_passages(fiche, min_chars=0))
    assert "NAVIGATION" not in tout
    assert "cph" not in tout                               # identifiants techniques (PivotLocal) exclus


def test_chapitre_trop_long_coupe_par_cas_avec_chemin(fiche):
    ps = pf.fiche_passages(fiche, max_chars=120, min_chars=0)
    prive = [p for p in ps if p["situation"] == "Secteur privé"]
    assert len(prive) > 1
    assert any(p["sous_chemin"] == "Cas : Démission" for p in prive)
    assert all(p["en_tete"].startswith("Rupture du contrat › Secteur privé › Préavis") for p in prive)


def test_morceau_trop_court_colle_au_suivant():
    """Constat du 19/11 (F10033) : la phrase « …dans l'une des situations suivantes : » restait seule."""
    annonce = ["Dans l'une des situations suivantes :"]
    suite = ["Règle détaillée " * 5]
    out = pf._merge_short([("", annonce, 1000), ("Cas : A", suite, 1000)], min_chars=60)
    assert out == [("Cas : A", annonce + suite)]


def test_pas_de_fusion_qui_ferait_deborder():
    annonce = ["Annonce courte."]
    suite = ["x" * 95]
    out = pf._merge_short([("", annonce, 100), ("Cas : A", suite, 100)], min_chars=60)
    assert out == [("", annonce), ("Cas : A", suite)]


def test_fiche_sans_contenu(tmp_path):
    p = tmp_path / "F1.xml"
    p.write_text('<Publication ID="F1"><Problematiques><Problematique/></Problematiques></Publication>', encoding="utf-8")
    assert pf.fiche_passages(p) == []


def test_select_fiches_options_A_et_B():
    f = pd.DataFrame({"id": ["F1", "F2", "F3"], "theme": ["Logement", "Justice", "Logement"], "nb_caracteres_contenu": [10, 10, 0]})
    assert list(pf.select_fiches(f, {"mode": "all_with_content"})["id"]) == ["F1", "F2"]
    assert list(pf.select_fiches(f, {"mode": "themes", "themes": ["Logement"]})["id"]) == ["F1"]
    with pytest.raises(ValueError):
        pf.select_fiches(f, {"mode": "autre"})


def test_passages_table(fiche):
    df = pf.passages_table(fiche.parent, ["F500"], min_chars=0)
    assert list(df.columns) == pf.PASSAGE_COLUMNS
    assert df["passage_id"].is_unique and len(df) == 3


def test_limite_de_taille_en_tete_compris(fiche):
    """Bug du 19/11 : la limite ne comptait pas l'en-tête ; 154 passages sur 502 la dépassaient."""
    for max_chars in (150, 200, 400):
        for p in pf.fiche_passages(fiche, max_chars=max_chars, min_chars=60):
            longest_line = max(len(l) for l in p["contenu"].split("\n"))
            assert p["nb_caracteres"] <= max_chars or longest_line > max_chars - len(p["en_tete"])
