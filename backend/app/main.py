"""Point d’entrée de l’API FastAPI."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from http import HTTPStatus
from typing import Literal

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError

from .config import Settings
from .db import database_url

DATABASE_UNAVAILABLE = "DATABASE_UNAVAILABLE"
DATABASE_TIMEOUT_SECONDS = 3


class HealthResponse(BaseModel):
    """Indique que l’API et la base répondent."""

    status: Literal["ok"] = "ok"


class HealthError(BaseModel):
    """Décrit l’indisponibilité de la base."""

    detail: str
    code: str = DATABASE_UNAVAILABLE


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construit l’application et prépare sa connexion PostgreSQL."""
    config = settings if settings is not None else Settings()
    engine = (
        create_engine(
            database_url(config),
            pool_pre_ping=True,
            connect_args={"connect_timeout": DATABASE_TIMEOUT_SECONDS},
        )
        if config.database_url
        else None
    )

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        """Libère les connexions à l’arrêt de l’API."""
        try:
            yield
        finally:
            if engine is not None:
                engine.dispose()

    application = FastAPI(title=config.app_name, lifespan=lifespan)

    @application.get(
        "/health",
        response_model=HealthResponse,
        responses={HTTPStatus.SERVICE_UNAVAILABLE: {"model": HealthError}},
    )
    def health() -> HealthResponse | JSONResponse:
        """Vérifie qu’une requête simple aboutit auprès de PostgreSQL."""
        try:
            if engine is not None:
                with engine.connect() as connection:
                    connection.execute(text("SELECT 1"))
                return HealthResponse()
        except SQLAlchemyError:
            pass

        error = HealthError(detail="La base de données est indisponible.")
        return JSONResponse(
            status_code=HTTPStatus.SERVICE_UNAVAILABLE, content=error.model_dump()
        )

    return application


app = create_app()
