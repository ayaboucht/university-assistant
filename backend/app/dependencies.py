"""Dépendances de contrôle d’identité et de rôle."""

from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .academic_email import academic_email
from .config import Settings
from .db import get_db
from .errors import ApiError
from .models import User, UserRole
from .security import authentication_required, token_subject

bearer = HTTPBearer(auto_error=False)


def get_settings(request: Request) -> Settings:
    """Récupère la configuration de l’application utilisée par la requête."""
    return request.app.state.settings


def get_token_subject(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> UUID:
    """Lit et valide le jeton Bearer avant tout accès à la base."""
    if credentials is None:
        raise authentication_required()
    return token_subject(credentials.credentials, settings)


def get_current_user(
    subject: Annotated[UUID, Depends(get_token_subject)],
    session: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> User:
    """Charge le compte authentifié et vérifie son état actuel."""
    user = session.get(User, subject)
    if user is None:
        raise authentication_required()
    if (
        not settings.dev_login_available
        and academic_email(user.email, settings) is None
    ):
        raise authentication_required()
    if not user.is_active:
        raise ApiError(
            HTTPStatus.FORBIDDEN, "Ce compte est désactivé.", "ACCOUNT_INACTIVE"
        )
    return user


def require_admin(user: Annotated[User, Depends(get_current_user)]) -> User:
    """Réserve l’accès aux utilisateurs dont le rôle actuel est administrateur."""
    if user.role != UserRole.ADMIN:
        raise ApiError(
            HTTPStatus.FORBIDDEN,
            "Cette action est réservée aux administrateurs.",
            "ADMIN_REQUIRED",
        )
    return user
