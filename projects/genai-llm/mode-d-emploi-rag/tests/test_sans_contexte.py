"""Tests de la référence 1 (LLM seul) avec un faux LLM : lecture du JSON, nouvel essai, notation."""

import json
from types import SimpleNamespace

import pytest

from modedemploi.eval.questions import QuestionRef
from modedemploi.eval.references import indices_autre_pays, noter_sans_contexte
from modedemploi.llm.client import LLMClient
from modedemploi.systems.sans_contexte import SansContexte
from modedemploi.systems.sortie import extraire_json


class FauxLLM:
    """Renvoie les contenus prévus, un par appel."""

    def __init__(self, *contenus):
        self.contenus = list(contenus)
        self.messages_recus = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, messages, **kwargs):
        self.messages_recus.append(messages)
        msg = SimpleNamespace(content=self.contenus.pop(0), tool_calls=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)],
                               usage=SimpleNamespace(prompt_tokens=100, completion_tokens=20, completion_tokens_details=None))


def _systeme(faux):
    return SansContexte(LLMClient(name="faux", model="faux", rpm=100, tpm=10**6, cache_dir=None, transport=faux))


REP_GA = {"comportement": "repondre", "pays": "GA", "reponse": "La période d'essai est d'un mois, renouvelable.", "renvoi": None}


def test_extraire_json_tolere_les_balises():
    assert extraire_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert extraire_json('Voici : {"a": 1} voilà') == {"a": 1}
    with pytest.raises(ValueError):
        extraire_json("pas de json")


def test_le_message_porte_le_pays_et_les_regles():
    faux = FauxLLM(json.dumps(REP_GA))
    _systeme(faux).repondre("Combien dure ma période d'essai ?", "GA")
    systeme, utilisateur = faux.messages_recus[0]
    assert "preciser_pays" in systeme["content"]
    assert utilisateur["content"].startswith("Pays choisi : Gabon")


def test_un_seul_nouvel_essai_si_format_invalide():
    faux = FauxLLM("je ne sais pas faire du JSON", json.dumps(REP_GA))
    s = _systeme(faux).repondre("?", "GA")
    assert s["essais"] == 2 and s["reponse"].pays == "GA" and s["jetons"] == 240
    assert "Format invalide" in faux.messages_recus[1][-1]["content"]
    s2 = _systeme(FauxLLM("non", "toujours non")).repondre("?", "GA")
    assert s2["reponse"] is None and s2["erreur"]


def test_notation_et_indices_de_l_autre_pays():
    q = QuestionRef(id="GA-001", split="dev", pays="GA", question="Période d'essai ?", comportement_attendu="repondre",
                    unites_attendues=["GA-CT-A045"], faits_cles=[["un mois", "1 mois"]], type=["F", "J"])
    s = _systeme(FauxLLM(json.dumps(REP_GA))).repondre(q.question, q.pays)
    n = noter_sans_contexte(q, s)
    assert n["comportement_ok"] and n["faits"] == 1.0 and n["pays_annonce_ok"] and n["indices_autre_pays"] == []
    assert indices_autre_pays("Saisissez le conseil de prud'hommes", "GA") == ["prud'homme"]
    assert indices_autre_pays("Contactez la CNSS", "FR") == ["cnss"]
    assert indices_autre_pays("une cafetière", "GA") == []          # « caf » seulement en mot entier
