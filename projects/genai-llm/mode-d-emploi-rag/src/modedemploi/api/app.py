"""L'API FastAPI : une page, une route de santé, une route de question.

Lancer :  uvicorn modedemploi.api.app:app --port 8000
"""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from modedemploi.api.service import Service, ServiceIndisponible

PAGE = Path(__file__).parent / "static" / "index.html"


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    pays: Literal["FR", "GA"]          # obligatoire : jamais de réponse sans juridiction choisie


def creer_app(service: Service | None = None) -> FastAPI:
    """service : injecté par les tests ; sinon construit au démarrage depuis configs/config.yaml."""

    @asynccontextmanager
    async def cycle(app: FastAPI):
        if service is None:
            from modedemploi.api.service import construire_service
            from modedemploi.config import load_config
            app.state.service = construire_service(load_config())
        else:
            app.state.service = service
        yield

    app = FastAPI(title="Jeune Actif, mode d'emploi", version="0.6.0", lifespan=cycle)

    @app.get("/", include_in_schema=False)
    def page():
        return FileResponse(PAGE, media_type="text/html; charset=utf-8")

    @app.get("/sante")
    def sante():
        s: Service = app.state.service
        return {"statut": "ok", "passages": s.nb_passages, "modeles": [nom for nom, _ in s.systemes]}

    @app.post("/question")
    def question(q: Question):
        s: Service = app.state.service
        try:
            return s.repondre(q.question.strip(), q.pays)
        except ServiceIndisponible:
            raise HTTPException(503, "Le service est momentanément surchargé. Réessaie dans une minute.")

    return app


app = creer_app()
