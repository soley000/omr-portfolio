"""Le format d'une réponse du système (phase 2, fixé le 20/11/2026 avant toute mesure).

Une réponse est un objet structuré, vérifié par Pydantic, comme `Answer` dans ChargeDesk :
le système ne peut pas « répondre » sans citer, ni citer un identifiant mal formé.
"""

from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

Comportement = Literal["repondre", "renvoyer", "refuser", "preciser_pays"]
Pays = Literal["FR", "GA"]

# F10033#001 (fiche Service-Public) ou GA-CT-A045#000 / GA-CT-A001-1#000 (article du Code du travail gabonais)
RE_PASSAGE_ID = re.compile(r"^(F\d+|GA-CT-A\d{3}(?:-\d+)?)#\d{3}$")


def pays_du_passage(passage_id: str) -> Pays:
    """Le pays se lit dans l'identifiant : GA-… pour le Gabon, F… pour la France."""
    return "GA" if passage_id.startswith("GA-") else "FR"


def unite_du_passage(passage_id: str) -> str:
    """Fiche ou article d'origine : 'F10033#001' -> 'F10033'. Sert à noter la recherche
    indépendamment du découpage (un autre découpage change les numéros de passage, pas la fiche)."""
    return passage_id.split("#", 1)[0]


def _check_ids(ids: list[str]) -> list[str]:
    mauvais = [i for i in ids if not RE_PASSAGE_ID.match(i)]
    if mauvais:
        raise ValueError(f"Identifiants de passage mal formés : {mauvais}")
    return ids


class DroitVoisin(BaseModel):
    """Ce que le jeune n'a pas demandé mais devrait savoir (ex. : recours aux prud'hommes). Toujours sourcé."""

    texte: str = Field(min_length=1)
    citations: list[str] = Field(min_length=1)

    @field_validator("citations")
    @classmethod
    def _ids(cls, v: list[str]) -> list[str]:
        return _check_ids(v)


class Answer(BaseModel):
    comportement: Comportement
    pays: Pays | None = None
    reponse: str = Field(min_length=1)
    citations: list[str] = Field(default_factory=list)
    renvoi: str | None = None
    droits_voisins: list[DroitVoisin] = Field(default_factory=list)

    @field_validator("citations")
    @classmethod
    def _ids(cls, v: list[str]) -> list[str]:
        return _check_ids(v)

    @model_validator(mode="after")
    def _coherence(self):
        if self.comportement in ("repondre", "renvoyer") and self.pays is None:
            raise ValueError("Une réponse ou un renvoi doit indiquer le pays.")
        if self.comportement == "repondre" and not self.citations:
            raise ValueError("Pas de réponse sans citation.")
        if self.comportement == "renvoyer" and not (self.renvoi or "").strip():
            raise ValueError("Un renvoi doit nommer l'organisme ou le simulateur.")
        if self.comportement in ("refuser", "preciser_pays") and (self.citations or self.droits_voisins):
            raise ValueError("Un refus ou une demande de pays ne cite rien.")
        return self

    def toutes_les_citations(self) -> list[str]:
        """Citations de la réponse et des droits voisins, sans doublon, dans l'ordre."""
        vues: list[str] = []
        for c in self.citations + [c for d in self.droits_voisins for c in d.citations]:
            if c not in vues:
                vues.append(c)
        return vues
