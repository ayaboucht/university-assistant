"""Réponses d’erreur communes aux routes de l’API."""

from http import HTTPStatus

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel


class ErrorResponse(BaseModel):
    """Expose un message lisible accompagné d’un code stable."""

    detail: str
    code: str


class ApiError(Exception):
    """Associe une erreur métier à une réponse HTTP."""

    def __init__(
        self,
        status_code: HTTPStatus,
        detail: str,
        code: str,
        headers: dict[str, str] | None = None,
    ) -> None:
        """Conserve la réponse et les en-têtes à transmettre."""
        super().__init__(detail)
        self.status_code = status_code
        self.body = ErrorResponse(detail=detail, code=code)
        self.headers = headers


def database_unavailable() -> ApiError:
    """Signale que PostgreSQL ne répond pas."""
    return ApiError(
        HTTPStatus.SERVICE_UNAVAILABLE,
        "La base de données est indisponible.",
        "DATABASE_UNAVAILABLE",
    )


async def api_error_handler(_request: Request, error: ApiError) -> JSONResponse:
    """Traduit une erreur métier en réponse JSON."""
    return JSONResponse(
        status_code=error.status_code,
        content=error.body.model_dump(),
        headers=error.headers,
    )


async def validation_error_handler(
    _request: Request, _error: RequestValidationError
) -> JSONResponse:
    """Signale que les données reçues ne respectent pas le contrat."""
    body = ErrorResponse(
        detail="Les données de la requête sont invalides.", code="VALIDATION_ERROR"
    )
    return JSONResponse(
        status_code=HTTPStatus.UNPROCESSABLE_ENTITY, content=body.model_dump()
    )
