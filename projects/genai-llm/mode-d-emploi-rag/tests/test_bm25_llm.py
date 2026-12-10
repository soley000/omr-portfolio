"""Tests de la référence 2 (BM25 + LLM) avec un faux LLM : contexte, citations, notation."""

import json
from types import SimpleNamespace

import pandas as pd

from modedemploi.eval.questions import QuestionRef
from modedemploi.eval.references import comparer, noter_avec_contexte
from modedemploi.index.bm25 import IndexBM25
from modedemploi.llm.client import LLMClient
from modedemploi.systems.bm25_llm import Bm25LLM

PASSAGES = pd.DataFrame([
    {"passage_id": "F1643#001", "pays": "FR", "texte": "Période d'essai : en CDI, l'employé a une période d'essai de 2 mois.",
     "date_modif": pd.Timestamp("2026-01-01"), "url": "u1"},
    {"passage_id": "GA-CT-A049#000", "pays": "GA", "texte": "Article 49 : période d'essai d'un mois pour les employés.",
     "date_modif": pd.Timestamp("2021-11-19"), "url": "u2"},
])


class FauxLLM:
    def __init__(self, *contenus):
        self.contenus, self.recus = list(contenus), []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, messages, **kw):
        self.recus.append(messages)
        msg = SimpleNamespace(content=self.contenus.pop(0), tool_calls=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)],
                               usage=SimpleNamespace(prompt_tokens=500, completion_tokens=40, completion_tokens_details=None))


def _systeme(faux):
    client = LLMClient(name="f", model="f", rpm=100, tpm=10**6, cache_dir=None, transport=faux)
    return Bm25LLM(client, PASSAGES, IndexBM25(PASSAGES), k=5)


def _rep(**kw):
    base = {"comportement": "repondre", "pays": "GA", "reponse": "La période d'essai d'un employé est d'un mois.",
            "citations": ["GA-CT-A049#000"], "renvoi": None}
    return json.dumps({**base, **kw})


Q_GA = QuestionRef(id="GA-001", split="dev", pays="GA", question="Combien dure ma période d'essai ?",
                   comportement_attendu="repondre", unites_attendues=["GA-CT-A049"], faits_cles=[["un mois"]], type=["J"])


def test_le_llm_ne_recoit_que_les_passages_du_pays():
    faux = FauxLLM(_rep())
    s = _systeme(faux).repondre(Q_GA.question, "GA")
    utilisateur = faux.recus[0][1]["content"]
    assert "[GA-CT-A049#000]" in utilisateur and "F1643" not in utilisateur
    assert "version du 2021-11-19" in utilisateur
    assert s["contexte"] == ["GA-CT-A049#000"] and s["reponse"].citations == ["GA-CT-A049#000"]


def test_sans_pays_aucune_recherche():
    faux = FauxLLM(json.dumps({"comportement": "preciser_pays", "pays": None, "reponse": "France ou Gabon ?",
                               "citations": [], "renvoi": None}))
    s = _systeme(faux).repondre("Combien dure une période d'essai ?", None)
    assert s["contexte"] == [] and "aucun passage" in faux.recus[0][1]["content"]


def test_repondre_sans_citation_est_refuse_puis_corrige():
    faux = FauxLLM(_rep(citations=[]), _rep())
    s = _systeme(faux).repondre(Q_GA.question, "GA")
    assert s["essais"] == 2 and "citation" in faux.recus[1][-1]["content"]


def test_notation_complete():
    corpus = set(PASSAGES["passage_id"])
    bon = noter_avec_contexte(Q_GA, _systeme(FauxLLM(_rep())).repondre(Q_GA.question, "GA"), corpus)
    assert bon["comportement_ok"] and bon["faits"] == 1.0 and bon["cite_une_unite_attendue"]
    assert bon["recherche_ok"] == 1.0 and not bon["mauvaise_juridiction"] and bon["citations_hors_contexte"] == 0
    # citer un passage français dans une réponse pour le Gabon : mauvaise juridiction et hors contexte
    faux = noter_avec_contexte(Q_GA, _systeme(FauxLLM(_rep(citations=["F1643#001"]))).repondre(Q_GA.question, "GA"), corpus)
    assert faux["mauvaise_juridiction"] and faux["citations_hors_contexte"] == 1
    tab = comparer({"bm25_llm": pd.DataFrame([bon, faux])})
    assert tab.loc["mauvaise juridiction", "bm25_llm"] == 0.5


def test_consignes_v1_inchangees_et_v2_au_choix():
    from modedemploi.systems.consignes import REGLES, messages_avec_contexte
    v1 = messages_avec_contexte("q", "FR", [])[0]["content"]
    v2 = messages_avec_contexte("q", "FR", [], version="v2")[0]["content"]
    assert v1.startswith(REGLES) and "Profil par défaut" not in v1      # le cache de la phase 4 reste valable
    assert "Profil par défaut" in v2 and "date limite" in v2


class FauxMoteur:
    def chercher(self, question, pays, k=5):
        return [("GA-CT-A049#000", 1.0)] if pays == "GA" else [("F1643#001", 1.0)]


def test_le_moteur_de_recherche_est_interchangeable():
    faux = FauxLLM(_rep())
    client = LLMClient(name="f", model="f", rpm=100, tpm=10**6, cache_dir=None, transport=faux)
    s = Bm25LLM(client, PASSAGES, FauxMoteur(), k=5, consignes="v2").repondre(Q_GA.question, "GA")
    assert s["contexte"] == ["GA-CT-A049#000"]
    assert "Profil par défaut" in faux.recus[0][0]["content"]
