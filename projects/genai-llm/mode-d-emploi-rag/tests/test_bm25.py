"""Tests de la recherche BM25 (phase 4) : jetons, filtre pays, évaluation de la recherche."""

import pandas as pd
import pytest

from modedemploi.eval.questions import QuestionRef
from modedemploi.eval.recherche import evaluer_recherche, resume
from modedemploi.index.bm25 import IndexBM25, jetons

PASSAGES = pd.DataFrame([
    {"passage_id": "F1643#001", "pays": "FR", "texte": "Période d'essai › Durée : la période d'essai du salarié en CDI dure 2 mois."},
    {"passage_id": "F2258#001", "pays": "FR", "texte": "Congés payés : le salarié acquiert 2,5 jours de congés par mois."},
    {"passage_id": "F2360#001", "pays": "FR", "texte": "Conseil de prud'hommes : saisir le conseil par requête."},
    {"passage_id": "GA-CT-A025#001", "pays": "GA", "texte": "Article 25 : la période d'essai de l'employé est d'un mois."},
    {"passage_id": "GA-CT-A200#001", "pays": "GA", "texte": "Article 200 : le travailleur a droit à deux jours de congé par mois."},
])


def test_jetons_normalise_et_retire_les_mots_vides():
    assert jetons("L'employeur a refusé mes congés") == ["employeur", "refuse", "conges"]


def test_jetons_racinise():
    idx = IndexBM25(PASSAGES, stemmer="french")
    assert jetons("congés", idx._stemmer) == jetons("congé", idx._stemmer)


def test_un_index_par_pays_et_jamais_l_autre_pays():
    idx = IndexBM25(PASSAGES)
    assert idx.pays == ["FR", "GA"]
    fr = idx.chercher("combien dure ma période d'essai", "FR", k=5)
    ga = idx.chercher("combien dure ma période d'essai", "GA", k=5)
    assert fr[0][0] == "F1643#001" and all(pid.startswith("F") for pid, _ in fr)
    assert ga[0][0] == "GA-CT-A025#001" and all(pid.startswith("GA-") for pid, _ in ga)


def test_pays_inconnu_et_question_vide():
    idx = IndexBM25(PASSAGES)
    with pytest.raises(ValueError):
        idx.chercher("congés", "BE")
    assert idx.chercher("le la les", "FR") == []


def _q(id_, split, pays, unites, comportement="repondre"):
    return QuestionRef(id=id_, split=split, pays=pays, question="période d'essai durée",
                       comportement_attendu=comportement, unites_attendues=unites, faits_cles=[], type=["F"])


def test_evaluer_recherche_dev_seulement():
    idx = IndexBM25(PASSAGES)
    qs = [_q("A", "dev", "FR", ["F1643"]), _q("B", "dev", "GA", ["GA-CT-A200"]), _q("C", "test", "FR", ["F1643"]),
          QuestionRef(id="D", split="dev", pays=None, question="?", comportement_attendu="preciser_pays")]
    r = evaluer_recherche(qs, idx.chercher, k=1)
    assert list(r["id"]) == ["A", "B"]                     # test fermé, question sans pays ignorée
    assert r.set_index("id").loc["A", "hit"] == 1.0
    assert pd.isna(r.set_index("id").loc["B", "rang"])     # aucun mot commun : l'article 200 n'est pas trouvé
    tab = resume(r, k=1)
    assert tab.loc["Total", "questions"] == 2 and tab.loc["Total", "hit@1"] == 0.5


def test_le_test_reste_ferme():
    idx = IndexBM25(PASSAGES)
    with pytest.raises(PermissionError):
        evaluer_recherche([_q("C", "test", "FR", ["F1643"])], idx.chercher, split="test")
