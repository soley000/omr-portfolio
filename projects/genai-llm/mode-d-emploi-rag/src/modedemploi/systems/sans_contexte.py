"""Référence 1 : le LLM seul, sans document. Ce qu'il « sait » de mémoire, et ce qu'il invente.

Une sortie au mauvais format a droit à un seul nouvel essai, avec l'erreur expliquée (comme ChargeDesk).
"""

from __future__ import annotations

from pydantic import ValidationError

from modedemploi.llm.client import LLMClient
from modedemploi.systems.consignes import messages_sans_contexte
from modedemploi.systems.sortie import ReponseLibre, extraire_json, message_erreur


class SansContexte:
    nom = "sans_contexte"

    def __init__(self, client: LLMClient):
        self.client = client

    def repondre(self, question: str, pays: str | None) -> dict:
        messages = messages_sans_contexte(question, pays)
        latence = jetons = 0
        erreur = None
        for essai in range(2):
            r = self.client.chat(messages)
            latence += r.latency_s
            jetons += r.prompt_tokens + r.completion_tokens
            try:
                rep = ReponseLibre(**extraire_json(r.content))
                return {"reponse": rep, "brut": r.content, "latence_s": round(latence, 3), "jetons": jetons,
                        "essais": essai + 1, "erreur": None, "en_cache": r.cached}
            except (ValueError, ValidationError) as e:
                erreur = message_erreur(e)
                messages = messages + [{"role": "assistant", "content": r.content or ""},
                                       {"role": "user", "content": f"Format invalide ({erreur}). "
                                        "Renvoie seulement l'objet JSON demandé."}]
        return {"reponse": None, "brut": r.content, "latence_s": round(latence, 3), "jetons": jetons,
                "essais": 2, "erreur": erreur, "en_cache": r.cached}
