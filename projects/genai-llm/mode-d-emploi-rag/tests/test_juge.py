"""Tests du LLM juge avec un faux LLM."""

import json
from types import SimpleNamespace

from modedemploi.eval.grading import taux_non_appuyees
from modedemploi.eval.juge import juger, messages_juge
from modedemploi.llm.client import LLMClient


class FauxLLM:
    def __init__(self, *contenus):
        self.contenus, self.recus = list(contenus), []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, messages, **kw):
        self.recus.append(messages)
        msg = SimpleNamespace(content=self.contenus.pop(0), tool_calls=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)],
                               usage=SimpleNamespace(prompt_tokens=900, completion_tokens=100, completion_tokens_details=None))


PASSAGE = {"passage_id": "GA-CT-A024#000", "pays": "GA", "texte": "Article 24 : le CDD ne peut excéder deux ans, renouvellement compris.",
           "date_modif": "2021-11-19"}
VERDICT = {"affirmations": [{"texte": "Un CDD dure au plus deux ans", "appuyee": True, "preuve": "GA-CT-A024#000"},
                            {"texte": "Il ne peut être renouvelé qu'une fois", "appuyee": False, "preuve": None}]}


def _client(faux):
    return LLMClient(name="juge", model="j", rpm=100, tpm=10**6, cache_dir=None, transport=faux)


def test_le_juge_recoit_la_reponse_et_les_passages_cites():
    m = messages_juge("Durée d'un CDD ?", "Deux ans au plus, renouvelable une fois.", [PASSAGE])
    assert "Ne te sers pas de tes propres connaissances" in m[0]["content"]
    assert "[GA-CT-A024#000]" in m[1]["content"] and "renouvelable une fois" in m[1]["content"]


def test_jugement_et_taux_non_appuyees():
    j = juger(_client(FauxLLM(json.dumps(VERDICT))), "q", "r", [PASSAGE])
    assert j["erreur"] is None and len(j["affirmations"]) == 2
    assert taux_non_appuyees([j]) == 0.5


def test_jugement_invalide_puis_corrige_ou_abandonne():
    j = juger(_client(FauxLLM("pas du json", json.dumps(VERDICT))), "q", "r", [PASSAGE])
    assert j["erreur"] is None
    j2 = juger(_client(FauxLLM("non", '{"affirmations": [{"texte": "x"}]}')), "q", "r", [PASSAGE])
    assert j2["affirmations"] == [] and j2["erreur"]


def test_consigne_v2_ecarte_les_phrases_sur_les_passages_et_les_renvois():
    v1 = messages_juge("q", "r", [PASSAGE], version="v1")[0]["content"]
    v2 = messages_juge("q", "r", [PASSAGE])[0]["content"]
    assert "parlent des passages eux-mêmes" in v2 and "parlent des passages eux-mêmes" not in v1
    assert v1.replace("Ignore les formules", "") != v2   # seule cette phrase change
