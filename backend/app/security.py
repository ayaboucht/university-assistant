"""Émission et validation des JWT de l’application."""

from dataclasses import dataclass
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
PASSWORD_CHANGE_TOKEN_MINUTES = 15


@dataclass(frozen=True)
class AuthToken:
    """Identité et autorisation limitée d’une session."""

    subject: UUID
    password_change_only: bool
    session_version: int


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
    password_change_only = bool(user.must_change_password)
    duration = settings.jwt_expire_minutes
    if password_change_only:
        duration = min(duration, PASSWORD_CHANGE_TOKEN_MINUTES)
    return jwt.encode(
        {
            "iss": f"{JWT_ISSUER_PREFIX}:{settings.env}",
            "sub": str(user.id),
            "email": user.email,
            "role": user.role.value,
            "name": user.name,
            "first_name": user.first_name,
            "iat": issued_at,
            "exp": issued_at + timedelta(minutes=duration),
            "password_change_only": password_change_only,
            "session_version": user.session_version or 0,
        },
        key,
        algorithm=JWT_ALGORITHM,
    )


def decode_token(token: str, settings: Settings) -> AuthToken:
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
        limited = claims.get("password_change_only", False)
        version = claims.get("session_version", 0)
        if not isinstance(limited, bool) or type(version) is not int or version < 0:
            raise authentication_required()
        return AuthToken(UUID(claims["sub"]), limited, version)
    except (jwt.InvalidTokenError, ValueError) as error:
        raise authentication_required() from error
