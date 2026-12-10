"""Tests du client LLM avec un faux fournisseur : aucune clé, aucun appel réseau (compatible CI)."""

from types import SimpleNamespace

import pytest

from modedemploi.llm.client import LLMClient, QuotaExhausted


class FauxTransport:
    """Imite openai.OpenAI().chat.completions.create et compte les appels."""

    def __init__(self, contenu="OK", erreur=None):
        self.appels, self.contenu, self.erreur = 0, contenu, erreur
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **kwargs):
        self.appels += 1
        if self.erreur:
            raise self.erreur
        msg = SimpleNamespace(content=self.contenu, tool_calls=None)
        usage = SimpleNamespace(prompt_tokens=12, completion_tokens=3, completion_tokens_details=None)
        return SimpleNamespace(choices=[SimpleNamespace(message=msg)], usage=usage)


def _client(transport, cache_dir):
    return LLMClient(name="faux", model="faux-1", rpm=100, tpm=100_000, cache_dir=cache_dir, transport=transport)


def test_appel_puis_cache(tmp_path):
    t = FauxTransport("bonjour")
    c = _client(t, tmp_path)
    msgs = [{"role": "user", "content": "Salut"}]
    r1 = c.chat(msgs)
    r2 = c.chat(msgs)
    assert (r1.content, r1.cached, r1.prompt_tokens) == ("bonjour", False, 12)
    assert r2.cached and r2.content == "bonjour"
    assert t.appels == 1                       # le second appel vient du disque


def test_une_repetition_n_est_pas_dans_le_cache(tmp_path):
    t = FauxTransport()
    c = _client(t, tmp_path)
    c.chat([{"role": "user", "content": "x"}], rep=0)
    c.chat([{"role": "user", "content": "x"}], rep=1)
    assert t.appels == 2


class Erreur429(Exception):
    status_code = 429


def test_quota_du_jour(tmp_path):
    c = _client(FauxTransport(erreur=Erreur429("Quota exceeded: requests per day")), tmp_path)
    with pytest.raises(QuotaExhausted):
        c.chat([{"role": "user", "content": "x"}])
