"""Réponses d’erreur communes aux routes de l’API."""

from collections.abc import Mapping
from http import HTTPStatus

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

from .responses import Utf8JsonResponse

HTTP_ERROR_DETAILS = {
    HTTPStatus.BAD_REQUEST: ("La requête est incorrecte.", "BAD_REQUEST"),
    HTTPStatus.NOT_FOUND: ("La route demandée est introuvable.", "NOT_FOUND"),
    HTTPStatus.METHOD_NOT_ALLOWED: (
        "Cette méthode HTTP est interdite pour la route.",
        "METHOD_NOT_ALLOWED",
    ),
    HTTPStatus.REQUEST_ENTITY_TOO_LARGE: (
        "La requête dépasse la taille autorisée.",
        "PAYLOAD_TOO_LARGE",
    ),
    HTTPStatus.UNSUPPORTED_MEDIA_TYPE: (
        "Le format de la requête est incompatible.",
        "UNSUPPORTED_MEDIA_TYPE",
    ),
    HTTPStatus.INTERNAL_SERVER_ERROR: (
        "Une erreur interne est survenue.",
        "INTERNAL_ERROR",
    ),
}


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


def render_error(
    status_code: int,
    body: ErrorResponse,
    headers: Mapping[str, str] | None = None,
) -> Utf8JsonResponse:
    """Émet le format d’erreur partagé par les routes de l’API."""
    return Utf8JsonResponse(
        status_code=status_code, content=body.model_dump(), headers=headers
    )


def http_error_body(status_code: int) -> ErrorResponse:
    """Choisit un code et un message publics à partir du statut HTTP."""
    detail, code = HTTP_ERROR_DETAILS.get(
        status_code, ("La requête a échoué.", f"HTTP_{status_code}")
    )
    return ErrorResponse(detail=detail, code=code)


async def api_error_handler(_request: Request, error: ApiError) -> Utf8JsonResponse:
    """Traduit une erreur métier en réponse JSON."""
    return render_error(error.status_code, error.body, error.headers)


async def http_error_handler(
    _request: Request, error: StarletteHTTPException
) -> Utf8JsonResponse:
    """Normalise les erreurs HTTP et conserve les en-têtes de la réponse."""
    return render_error(
        error.status_code, http_error_body(error.status_code), error.headers
    )


async def validation_error_handler(
    _request: Request, _error: RequestValidationError
) -> Utf8JsonResponse:
    """Signale que les données reçues ne respectent pas le contrat."""
    body = ErrorResponse(
        detail="Les données de la requête sont invalides.", code="VALIDATION_ERROR"
    )
    return render_error(HTTPStatus.UNPROCESSABLE_ENTITY, body)


async def unexpected_error_handler(
    _request: Request, _error: Exception
) -> Utf8JsonResponse:
    """Renvoie une erreur publique en cas d’échec inattendu."""
    return render_error(
        HTTPStatus.INTERNAL_SERVER_ERROR,
        http_error_body(HTTPStatus.INTERNAL_SERVER_ERROR),
    )
