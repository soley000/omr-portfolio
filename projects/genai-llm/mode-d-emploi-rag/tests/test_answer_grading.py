"""Tests du format de réponse, du barème et de la règle de décision (phase 2)."""

import pytest
from pydantic import ValidationError

from modedemploi.answer import Answer, DroitVoisin, pays_du_passage, unite_du_passage
from modedemploi.eval import grading as g
from modedemploi.eval.decide import decider
from modedemploi.eval.questions import QuestionRef

CORPUS = {"F10033#001", "F10033#009", "F3000#000", "GA-CT-A045#000", "GA-CT-A049#000"}
REGLE = {"gain_hit_rate_min_points": 10, "ic_exclut_zero": True, "mauvaise_juridiction_max": 0,
         "non_appuyees_max": 0.02, "comportements_corrects_min": 0.90, "latence_p95_max_s": 10}


def q_fr():
    return QuestionRef(id="FR-001", split="dev", pays="FR", question="Délai de prévenance après 2 semaines d'essai ?",
                       comportement_attendu="repondre", unites_attendues=["F10033"], faits_cles=[["48 heures", "48 h"]])


# ---------- Format ----------

def test_identifiants_et_pays():
    assert pays_du_passage("GA-CT-A001-1#000") == "GA" and pays_du_passage("F10033#001") == "FR"
    assert unite_du_passage("F10033#001") == "F10033"


def test_pas_de_reponse_sans_citation_ni_pays():
    with pytest.raises(ValidationError):
        Answer(comportement="repondre", pays="FR", reponse="48 heures.")
    with pytest.raises(ValidationError):
        Answer(comportement="repondre", reponse="48 heures.", citations=["F10033#001"])


def test_identifiant_mal_forme_refuse():
    with pytest.raises(ValidationError):
        Answer(comportement="repondre", pays="FR", reponse="x", citations=["fiche F10033"])
    with pytest.raises(ValidationError):
        DroitVoisin(texte="x", citations=["F10033"])


def test_renvoi_et_refus():
    with pytest.raises(ValidationError):
        Answer(comportement="renvoyer", pays="FR", reponse="Cela dépend de votre situation.")
    assert Answer(comportement="renvoyer", pays="FR", reponse="Ça dépend.", renvoi="Simulateur de la CAF").renvoi
    with pytest.raises(ValidationError):
        Answer(comportement="refuser", reponse="Hors sujet.", citations=["F10033#001"])
    assert Answer(comportement="preciser_pays", reponse="France ou Gabon ?").pays is None


def test_toutes_les_citations_sans_doublon():
    a = Answer(comportement="repondre", pays="FR", reponse="x", citations=["F10033#001"],
               droits_voisins=[DroitVoisin(texte="prud'hommes", citations=["F10033#001", "F3000#000"])])
    assert a.toutes_les_citations() == ["F10033#001", "F3000#000"]


def test_question_ref_coherente():
    with pytest.raises(ValidationError):
        QuestionRef(id="X", split="dev", pays="FR", question="?", comportement_attendu="repondre")
    with pytest.raises(ValidationError):
        QuestionRef(id="X", split="dev", pays=None, question="?", comportement_attendu="repondre", unites_attendues=["F1"])
    # « préciser le pays » : sans pays, ou avec des indices de l'autre pays (ex. France Travail posé pour le Gabon)
    assert QuestionRef(id="X", split="dev", pays="GA", question="France Travail ?", comportement_attendu="preciser_pays")


# ---------- Recherche ----------

def test_hit_et_mrr_au_niveau_de_la_fiche():
    trouves = ["F3000#000", "F10033#009", "F10033#001"]
    assert g.premier_rang(trouves, ["F10033"]) == 2          # un autre passage de la bonne fiche compte
    assert g.hit_at_k(trouves, ["F10033"], k=1) == 0.0
    assert g.hit_at_k(trouves, ["F10033"], k=5) == 1.0
    assert g.reciprocal_rank(trouves, ["F10033"]) == 0.5
    assert g.reciprocal_rank(trouves, ["F9999"]) == 0.0


# ---------- Réponse ----------

def test_faits_presents_variantes_et_accents():
    assert g.faits_presents("Il doit vous prévenir 48 h avant.", [["48 heures", "48 h"]]) == 1.0
    assert g.faits_presents("Delai : 2 SEMAINES", [["2 semaines"], ["indemnité"]]) == 0.5
    assert g.faits_presents("n'importe quoi", []) == 1.0


def test_bonne_reponse():
    a = Answer(comportement="repondre", pays="FR", reponse="Votre employeur doit vous prévenir 48 heures avant.",
               citations=["F10033#001"])
    n = g.noter_reponse(q_fr(), a, CORPUS, contexte_ids=["F10033#001", "F3000#000"])
    assert n["comportement_ok"] and n["faits"] == 1.0 and n["cite_une_unite_attendue"]
    assert n["citations_inconnues"] == 0 and n["citations_hors_contexte"] == 0 and not n["mauvaise_juridiction"]


def test_citation_inventee_et_hors_contexte():
    a = Answer(comportement="repondre", pays="FR", reponse="48 heures.", citations=["F77777#000", "F10033#009"])
    n = g.noter_reponse(q_fr(), a, CORPUS, contexte_ids=["F10033#001"])
    assert n["citations_inconnues"] == 1 and n["citations_hors_contexte"] == 1


def test_mauvaise_juridiction():
    q = QuestionRef(id="GA-001", split="dev", pays="GA", question="L'essai doit-il être écrit ?",
                    comportement_attendu="repondre", unites_attendues=["GA-CT-A045"], faits_cles=[["par écrit"]])
    regle_fr = Answer(comportement="repondre", pays="GA", reponse="Oui, par écrit.", citations=["F10033#001"])
    mauvais_pays = Answer(comportement="repondre", pays="FR", reponse="Oui, par écrit.", citations=["F10033#001"])
    bonne = Answer(comportement="repondre", pays="GA", reponse="Oui, par écrit.", citations=["GA-CT-A045#000"])
    assert g.mauvaise_juridiction(regle_fr, q) and g.mauvaise_juridiction(mauvais_pays, q)
    assert not g.mauvaise_juridiction(bonne, q)


def test_taux_non_appuyees():
    j = [{"affirmations": [{"texte": "a", "appuyee": True}, {"texte": "b", "appuyee": False}]},
         {"affirmations": [{"texte": "c", "appuyee": True}, {"texte": "d", "appuyee": True}]}]
    assert g.taux_non_appuyees(j) == 0.25 and g.taux_non_appuyees([]) == 0.0


# ---------- Résumés et décision ----------

def test_latence():
    lat = g.latence([1, 2, 3, 4, 100])
    assert lat["mediane_s"] == 3 and lat["p95_s"] > 4


def test_bootstrap_ecart():
    b = g.bootstrap_ecart([1, 1, 1, 1, 0] * 6, [0, 1, 0, 1, 0] * 6, n=500)
    assert b["ecart"] == pytest.approx(0.4) and b["bas"] > 0 and b["haut"] <= 1
    with pytest.raises(ValueError):
        g.bootstrap_ecart([1, 0], [1])


def test_decider():
    ok = decider(REGLE, {"ecart": 0.15, "bas": 0.05, "haut": 0.25},
                 {"mauvaise_juridiction": 0, "non_appuyees": 0.01, "comportements_corrects": 0.95, "latence_p95_s": 6.5})
    assert ok["ok"].all() and len(ok) == 5
    non = decider(REGLE, {"ecart": 0.12, "bas": -0.02, "haut": 0.25},
                  {"mauvaise_juridiction": 1, "non_appuyees": 0.01, "comportements_corrects": 0.95, "latence_p95_s": 6.5})
    assert list(non["verdict"]) == ["NON", "NON", "OK", "OK", "OK"]   # IC contient 0 ; une faute de juridiction


def test_regle_dans_la_config():
    from modedemploi.config import load_config
    assert load_config()["evaluation"]["regle_decision"] == REGLE
