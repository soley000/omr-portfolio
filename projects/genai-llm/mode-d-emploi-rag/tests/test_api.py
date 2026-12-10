"""Tests de l'API de démonstration avec de faux systèmes : pas de LLM, pas d'index, pas de réseau."""

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from modedemploi.answer import Answer
from modedemploi.api.app import creer_app
from modedemploi.api.service import Service
from modedemploi.llm.client import QuotaExhausted, TransientError

PASSAGES = pd.DataFrame([
    {"passage_id": "F1643#001", "pays": "FR", "en_tete": "Période d'essai › CDI",
     "texte": "Période d'essai › CDI\nLa période d'essai d'un employé est de 2 mois.",
     "date_modif": pd.Timestamp("2026-07-01"), "url": "https://www.service-public.gouv.fr/particuliers/vosdroits/F1643"},
])


def _sortie(citations=("F1643#001",)):
    rep = Answer(comportement="repondre", pays="FR", reponse="Elle dure 2 mois.", citations=list(citations), renvoi=None)
    return {"reponse": rep, "erreur": None, "en_cache": False}


class Faux:
    def __init__(self, resultat):
        self.resultat, self.appels = resultat, 0

    def repondre(self, question, pays):
        self.appels += 1
        if isinstance(self.resultat, Exception):
            raise self.resultat
        return self.resultat


def _client(champion, repli):
    service = Service([("flash_lite", champion), ("gpt_oss", repli)], PASSAGES, "Démonstrateur")
    return TestClient(creer_app(service))


def test_page_et_sante():
    with _client(Faux(_sortie()), Faux(_sortie())) as c:
        assert "Démonstrateur" in c.get("/").text
        assert c.get("/sante").json() == {"statut": "ok", "passages": 1, "modeles": ["flash_lite", "gpt_oss"]}


def test_reponse_avec_sources_datees():
    with _client(Faux(_sortie()), Faux(_sortie())) as c:
        d = c.post("/question", json={"question": "Combien dure la période d'essai ?", "pays": "FR"}).json()
    assert d["comportement"] == "repondre" and d["modele"] == "flash_lite" and not d["repli"]
    s = d["sources"][0]
    assert s["url"].endswith("F1643") and s["date"] == "2026-07-01" and s["titre"] == "Période d'essai › CDI"


@pytest.mark.parametrize("panne", [TransientError("délai dépassé"), QuotaExhausted("quota du jour")])
def test_repli_si_le_champion_echoue(panne):
    repli = Faux(_sortie())
    with _client(Faux(panne), repli) as c:
        d = c.post("/question", json={"question": "Combien dure la période d'essai ?", "pays": "FR"}).json()
    assert d["modele"] == "gpt_oss" and d["repli"] and repli.appels == 1


def test_repli_si_format_invalide():
    invalide = {"reponse": None, "erreur": "JSON illisible", "en_cache": False}
    with _client(Faux(invalide), Faux(_sortie())) as c:
        assert c.post("/question", json={"question": "Période d'essai ?", "pays": "FR"}).json()["modele"] == "gpt_oss"


def test_message_propre_si_tout_echoue():
    with _client(Faux(TransientError("x")), Faux(TransientError("y"))) as c:
        r = c.post("/question", json={"question": "Période d'essai ?", "pays": "FR"})
    assert r.status_code == 503 and "Réessaie" in r.json()["detail"]


@pytest.mark.parametrize("corps", [{"question": "Période d'essai ?"},                 # pas de pays
                                   {"question": "Période d'essai ?", "pays": "BE"},   # pays inconnu
                                   {"question": "ok", "pays": "FR"},                  # trop court
                                   {"question": "x" * 501, "pays": "FR"}])            # trop long
def test_questions_refusees_avant_tout_appel(corps):
    champion = Faux(_sortie())
    with _client(champion, Faux(_sortie())) as c:
        assert c.post("/question", json=corps).status_code == 422
    assert champion.appels == 0


def test_citation_absente_du_corpus_signalee():
    with _client(Faux(_sortie(citations=("F9999#000",))), Faux(_sortie())) as c:
        s = c.post("/question", json={"question": "Période d'essai ?", "pays": "FR"}).json()["sources"][0]
    assert s["url"] is None and "introuvable" in s["titre"]
