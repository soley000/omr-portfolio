"""Le rendu de la démo échappe tout texte venant du LLM ou du corpus."""

from modedemploi.api.rendu import carte_reponse


def _d(**kw):
    base = {"comportement": "repondre", "pays_nom": "France", "reponse": "Elle dure 2 mois.", "renvoi": None,
            "sources": [{"id": "F1643#001", "titre": "Période d'essai › CDI", "url": "https://example.org/F1643",
                         "date": "2026-07-01", "pays": "FR", "extrait": "texte"}],
            "droits_voisins": [], "modele": "flash_lite", "repli": False, "latence_s": 1.5}
    return {**base, **kw}


def test_source_cliquable_et_date_francaise():
    h = carte_reponse(_d())
    assert 'href="https://example.org/F1643"' in h and "version du 01/07/2026" in h and "1,5 s" in h


def test_texte_du_llm_echappe():
    h = carte_reponse(_d(reponse='<script>alert("x")</script>', renvoi="<b>gras</b>"))
    assert "<script>" not in h and "&lt;script&gt;" in h and "<b>" not in h
