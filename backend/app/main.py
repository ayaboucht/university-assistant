"""Point d’entrée de l’API FastAPI."""

from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel

from .config import Settings


class HealthResponse(BaseModel):
    """Indique que l’API répond."""

    status: Literal["ok"] = "ok"


settings = Settings()
app = FastAPI(title=settings.app_name)


@app.get("/health")
def health() -> HealthResponse:
    """Renvoie l’état de l’API."""
    return HealthResponse()
