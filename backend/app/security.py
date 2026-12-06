"""Émission et validation des JWT de l’application."""

from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from uuid import UUID

import jwt

from .config import Settings
from .errors import ApiError
from .models import User

JWT_ALGORITHM = "HS256"
JWT_MIN_SECRET_BYTES = 32
JWT_ISSUER_PREFIX = "emsi-assistant"
JWT_REQUIRED_CLAIMS = ("iss", "sub", "iat", "exp")


def authentication_required() -> ApiError:
    """Construit le refus transmis lorsque l’identité est absente ou invalide."""
    return ApiError(
        HTTPStatus.UNAUTHORIZED,
        "Un jeton d’authentification valide est requis.",
        "AUTH_REQUIRED",
        {"WWW-Authenticate": "Bearer"},
    )


def signing_key(settings: Settings) -> str:
    """Vérifie la configuration de la clé de signature."""
    key = settings.jwt_secret.get_secret_value() if settings.jwt_secret else ""
    if len(key.encode("utf-8")) < JWT_MIN_SECRET_BYTES:
        raise ApiError(
            HTTPStatus.SERVICE_UNAVAILABLE,
            "La signature des jetons n’est pas configurée.",
            "AUTH_UNAVAILABLE",
        )
    return key


def issue_token(user: User, settings: Settings, key: str) -> str:
    """Signe un jeton contenant l’identité de l’utilisateur et sa date d’expiration."""
    issued_at = datetime.now(UTC)
    return jwt.encode(
        {
            "iss": f"{JWT_ISSUER_PREFIX}:{settings.env}",
            "sub": str(user.id),
            "email": user.email,
            "role": user.role.value,
            "name": user.name,
            "first_name": user.first_name,
            "iat": issued_at,
            "exp": issued_at + timedelta(minutes=settings.jwt_expire_minutes),
        },
        key,
        algorithm=JWT_ALGORITHM,
    )


def token_subject(token: str, settings: Settings) -> UUID:
    """Vérifie la signature, l’expiration et l’environnement du JWT."""
    key = signing_key(settings)
    try:
        claims = jwt.decode(
            token,
            key,
            algorithms=[JWT_ALGORITHM],
            issuer=f"{JWT_ISSUER_PREFIX}:{settings.env}",
            options={"require": JWT_REQUIRED_CLAIMS},
        )
        return UUID(claims["sub"])
    except (jwt.InvalidTokenError, ValueError) as error:
        raise authentication_required() from error
