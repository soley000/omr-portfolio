"""Lire la réponse JSON du LLM, même entourée de ```json … ``` ou d'une phrase."""

from __future__ import annotations

import json
import re

from pydantic import BaseModel, Field

from modedemploi.answer import Comportement, Pays


class ReponseLibre(BaseModel):
    """Réponse sans citation possible (référence 1 : le LLM n'a reçu aucun document)."""

    comportement: Comportement
    pays: Pays | None = None
    reponse: str = Field(min_length=1)
    renvoi: str | None = None


def extraire_json(texte: str | None) -> dict:
    """Le premier objet JSON du texte. Erreur ValueError si aucun objet lisible."""
    if not texte:
        raise ValueError("réponse vide")
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", texte.strip())
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        debut, fin = t.find("{"), t.rfind("}")
        if debut == -1 or fin <= debut:
            raise ValueError("aucun objet JSON dans la réponse") from None
        try:
            return json.loads(t[debut:fin + 1])
        except json.JSONDecodeError as e:
            raise ValueError(f"JSON illisible : {e}") from None


def message_erreur(e: Exception) -> str:
    """Le motif d'une erreur de format, en une ligne (sans l'adresse de la documentation pydantic)."""
    if hasattr(e, "errors"):
        err = e.errors()[0]
        lieu = ".".join(str(x) for x in err.get("loc", ())) or "réponse"
        return f"{lieu} : {err['msg']}"[:300]
    return str(e).splitlines()[0][:300]
