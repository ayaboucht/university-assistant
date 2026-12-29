"""Point d’entrée de l’API FastAPI."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from http import HTTPStatus
from typing import Literal

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException as StarletteHTTPException

from .admin_accounts import router as admin_accounts_router
from .auth import dev_router, router
from .config import Settings
from .conversations import router as conversations_router
from .db import database_url
from .documents import router as documents_router
from .errors import (
    ApiError,
    ErrorResponse,
    api_error_handler,
    database_unavailable,
    http_error_handler,
    unexpected_error_handler,
    validation_error_handler,
)
from .metrics import install_metrics
from .microsoft import router as microsoft_router
from .password_recovery import router as password_recovery_router
from .registration import router as registration_router
from .responses import Utf8JsonResponse

DATABASE_TIMEOUT_SECONDS = 3


class HealthResponse(BaseModel):
    """Indique que l’API et la base répondent."""

    status: Literal["ok"] = "ok"


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construit l’application et prépare sa connexion PostgreSQL."""
    config = settings if settings is not None else Settings()
    engine = (
        create_engine(
            database_url(config),
            pool_pre_ping=True,
            hide_parameters=True,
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

    application = FastAPI(
        title=config.app_name,
        lifespan=lifespan,
        default_response_class=Utf8JsonResponse,
        responses={HTTPStatus.INTERNAL_SERVER_ERROR: {"model": ErrorResponse}},
    )
    application.state.settings = config
    application.state.database_engine = engine
    metrics = install_metrics(application, config)
    application.add_exception_handler(ApiError, api_error_handler)
    application.add_exception_handler(StarletteHTTPException, http_error_handler)
    application.add_exception_handler(RequestValidationError, validation_error_handler)
    application.add_exception_handler(Exception, unexpected_error_handler)
    application.include_router(router)
    application.include_router(microsoft_router)
    application.include_router(registration_router)
    application.include_router(password_recovery_router)
    application.include_router(admin_accounts_router)
    application.include_router(conversations_router)
    application.include_router(documents_router)
    if config.dev_login_available:
        application.include_router(dev_router)

    @application.get(
        "/health",
        responses={HTTPStatus.SERVICE_UNAVAILABLE: {"model": ErrorResponse}},
    )
    def health() -> HealthResponse:
        """Vérifie qu’une requête simple aboutit auprès de PostgreSQL."""
        if engine is None:
            metrics.database_up.set(0)
            raise database_unavailable()
        try:
            with engine.connect() as connection:
                connection.execute(text("SELECT 1"))
        except SQLAlchemyError as error:
            metrics.database_up.set(0)
            raise database_unavailable() from error
        metrics.database_up.set(1)
        return HealthResponse()

    return application


app = create_app()
