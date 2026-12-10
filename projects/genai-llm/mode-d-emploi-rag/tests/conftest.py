"""Fichiers de test fabriqués : aucune donnée réelle nécessaire (compatible CI)."""

import zipfile

import pytest

FICHE = """<?xml version="1.0" encoding="UTF-8"?>
<Publication ID="F1234" type="Fiche Question-réponse">
  <dc:title xmlns:dc="http://purl.org/dc/elements/1.1/">Période d'essai</dc:title>
  <Texte><Paragraphe>Contenu.</Paragraphe></Texte>
</Publication>
"""


@pytest.fixture
def fake_zip(tmp_path):
    """Archive ZIP nommée en .xml, comme le vrai fichier du 29/10/2026."""
    raw = tmp_path / "raw"
    raw.mkdir()
    path = raw / "service-public_particuliers_2026-10-29.xml"
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr("F1234.xml", FICHE)
        zf.writestr("N19806.xml", FICHE.replace("F1234", "N19806").replace("Fiche Question-réponse", "Dossier"))
        zf.writestr("R5678.xml", FICHE.replace("F1234", "R5678"))
    return path


FICHE_COMPLETE = """<?xml version="1.0" encoding="UTF-8"?>
<Publication xmlns:dc="http://purl.org/dc/elements/1.1/" ID="F999" type="Fiche d'information conditionnée"
  dateDerniereModificationImportante="2022-01-15T00:00:00" spUrl="https://www.service-public.gouv.fr/particuliers/vosdroits/F999"
  champInconnuAjouteEn2027="oui">
  <dc:title>Période d'essai du salarié</dc:title>
  <dc:description>Règles de la période d'essai.</dc:description>
  <dc:subject>Travail - Formation</dc:subject>
  <dc:date>modified 2025-03-12</dc:date>
  <dc:source>https://www.legifrance.gouv.fr/a</dc:source>
  <dc:source>https://www.legifrance.gouv.fr/b</dc:source>
  <Audience>Particuliers</Audience>
  <FilDAriane><Niveau ID="N19806">Travail - Formation</Niveau></FilDAriane>
  <Theme ID="N19806"><Titre>Travail - Formation</Titre></Theme>
  <SousThemePere ID="N453">Contrat de travail</SousThemePere>
  <DossierPere ID="N19602"><Titre>Contrat</Titre><Fiche ID="F37731">Congés payés</Fiche></DossierPere>
  <Introduction><Texte><Paragraphe>Intro.</Paragraphe></Texte></Introduction>
  <Questionnaire><Question><Titre><Paragraphe>Vous êtes</Paragraphe></Titre></Question></Questionnaire>
  <ListeSituations affichage="onglet">
    <Situation><Titre>Apprenti</Titre><Texte><Paragraphe>Règle A.</Paragraphe></Texte></Situation>
    <Situation><Titre>Salarié</Titre><Texte><Paragraphe>Règle B.</Paragraphe></Texte></Situation>
  </ListeSituations>
  <NouvelleBaliseInconnue>ignorée</NouvelleBaliseInconnue>
  <VoirAussi><Dossier ID="N1">Congés payés et navigation</Dossier></VoirAussi>
</Publication>
"""


@pytest.fixture
def fiches_dir(tmp_path):
    d = tmp_path / "vosdroits"
    d.mkdir()
    (d / "F999.xml").write_text(FICHE_COMPLETE, encoding="utf-8")
    (d / "F1.xml").write_text(FICHE.replace("F1234", "F1"), encoding="utf-8")
    (d / "N19806.xml").write_text(FICHE, encoding="utf-8")  # pas une fiche F : ignorée
    return d
