"""Le format d'une question de référence (rempli en phase 3, figé par empreinte)."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from modedemploi.answer import Comportement, Pays


class QuestionRef(BaseModel):
    id: str                                   # ex. « FR-012 », « GA-004 »
    split: Literal["dev", "test"]
    pays: Pays | None                         # None : question posée sans pays ; « préciser le pays » aussi
                                              # quand la question contient des indices de l'autre pays
    question: str
    comportement_attendu: Comportement
    unites_attendues: list[str] = Field(default_factory=list)   # fiches ou articles qui contiennent la réponse
    faits_cles: list[list[str]] = Field(default_factory=list)   # chaque fait : variantes acceptées (« 48 heures », « 48 h »)
    type: list[str] = Field(default_factory=list)               # F, L, M, P, H, J (voir les questions types)

    @model_validator(mode="after")
    def _coherence(self):
        if self.comportement_attendu == "repondre" and not self.unites_attendues:
            raise ValueError(f"{self.id} : une question à répondre doit avoir au moins une fiche ou un article attendu.")
        if self.comportement_attendu == "repondre" and self.pays is None:
            raise ValueError(f"{self.id} : une question à répondre doit avoir un pays.")
        return self
