"""Tests du découpage du Code du travail gabonais, sur des lignes fabriquées (aucun PDF nécessaire, compatible CI).
Les cas reprennent ce qu'on a vu dans le vrai Journal officiel n°139 (19/11/2026)."""

from modedemploi.ingest import gabon_pdf as g

SOURCE = {"short_name": "Code du travail du Gabon", "date_texte": "2021-11-19",
          "consultation_url": "https://journal-officiel.ga/17956-022-2021-/"}

LIGNES = [
    (9, "Article 1 : décision de la Cour constitutionnelle, à ignorer"),
    (10, "Loi n°022/2021 du 19 novembre 2021 portant Code du"),
    (10, "TITRE I : DES DISPOSITIONS GENERALES"),
    (10, "Article 1er : La présente loi régit les relations de"),
    (10, "travail."),
    (10, "Article 1er-1 : Est considérée comme employeur toute"),
    (10, "personne."),
    (11, "TITRE II : DU CONTRAT DE TRAVAIL"),
    (11, "CHAPITRE I : DU CONTRAT INDIVIDUEL DE"),
    (11, "TRAVAIL"),
    (11, "Section 2 : De la conclusion et de la durée du contrat de"),
    (11, "travail"),
    (11, "Sous-section 2 : De la durée du contrat de travail"),
    (11, "a) Du contrat journalier ou hebdomadaire"),
    (11, "Article 25 : Le contrat peut être renouvelé dans les conditions de l'article 24 ci-"),
    (12, "dessus :"),
    (12, "- premier cas ;"),
    (12, "- second cas."),
    (12, "b) Du contrat de travail à durée déterminée à terme"),
    (12, "incertain"),
    (12, "Article 27 : Le terme n'est pas connu."),
    (13, "TITTRE VIII : DES DISPOSITIONS"),
    (13, "TRANSITOIRES ET FINALES"),
    (13, "Article 413 : La présente loi est exécutée comme loi de la République."),
    (13, "Fait à Libreville, le 19 novembre 2021"),
    (13, "Le Président de la République,"),
]


def test_lecture_bornee_et_numeros():
    arts = g.parse_code(LIGNES, page_offset=1610)
    assert [a["label"] for a in arts] == ["Article 1er", "Article 1er-1", "Article 25", "Article 27", "Article 413"]
    assert [a["numero"] for a in arts] == ["1", "1-1", "25", "27", "413"]
    assert "Président" not in " ".join(arts[-1]["alineas"])   # arrêt à « Fait à Libreville »
    assert arts[0]["page_jo"] == 1620 and arts[2]["page_jo"] == 1621


def test_chemin_titres_sur_deux_lignes_et_capitales():
    a25 = g.parse_code(LIGNES, 1610)[2]
    assert a25["titre"] == "Titre II : Du contrat de travail"
    assert a25["chapitre"] == "Chapitre I : Du contrat individuel de travail"
    assert a25["section"] == "Section 2 : De la conclusion et de la durée du contrat de travail"
    assert a25["sous_section"] == "Sous-section 2 : De la durée du contrat de travail"
    assert a25["paragraphe"] == "a) Du contrat journalier ou hebdomadaire"


def test_intertitre_suivant_ne_colle_pas_a_l_article():
    """Constat du 19/11 : « b) Du contrat… » se collait à la fin de l'article 26."""
    arts = g.parse_code(LIGNES, 1610)
    assert "Du contrat de travail" not in " ".join(arts[2]["alineas"])
    assert arts[3]["paragraphe"] == "b) Du contrat de travail à durée déterminée à terme incertain"


def test_coquille_tittre_et_niveaux_inferieurs_remis_a_zero():
    a413 = g.parse_code(LIGNES, 1610)[-1]
    assert a413["titre"] == "Titre VIII : Des dispositions transitoires et finales"
    assert a413["chapitre"] == "" and a413["paragraphe"] == ""


def test_alineas_trait_d_union_et_puces():
    a25 = g.parse_code(LIGNES, 1610)[2]
    assert a25["alineas"][0].endswith("l'article 24 ci-dessus :")
    assert a25["alineas"][1:] == ["- premier cas ;", "- second cas."]


def test_passages_format_commun():
    from modedemploi.ingest.passages_france import PASSAGE_COLUMNS
    df = g.article_passages(g.parse_code(LIGNES, 1610), SOURCE)
    assert list(df.columns) == PASSAGE_COLUMNS + ["page_jo"]
    assert list(df["fiche_id"]) == ["GA-CT-A001", "GA-CT-A001-1", "GA-CT-A025", "GA-CT-A027", "GA-CT-A413"]
    assert set(df["pays"]) == {"GA"} and df["passage_id"].is_unique
    r = df.iloc[2]
    assert r["en_tete"].startswith("Code du travail du Gabon › Titre II : Du contrat de travail ›")
    assert r["en_tete"].endswith("› Article 25") and r["texte"].startswith(r["en_tete"] + "\n")


def test_article_long_coupe_avec_suite():
    arts = [{"numero": "5", "label": "Article 5", "page_jo": 1620, "titre": "Titre I : X", "chapitre": "",
             "section": "", "sous_section": "", "paragraphe": "", "alineas": ["a" * 300, "b" * 300, "c" * 300]}]
    df = g.article_passages(arts, SOURCE, max_chars=500)
    assert len(df) > 1 and df.iloc[1]["en_tete"].endswith("(suite)")
    assert (df["nb_caracteres"] <= 500).all()
