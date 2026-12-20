"""Dépendances de contrôle d’identité et de rôle."""

from http import HTTPStatus
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from .academic_email import academic_email
from .config import Settings
from .db import get_db
from .errors import ApiError
from .models import User, UserRole
from .security import AuthToken, authentication_required, decode_token

bearer = HTTPBearer(auto_error=False)


def get_settings(request: Request) -> Settings:
    """Récupère la configuration de l’application utilisée par la requête."""
    return request.app.state.settings


def get_auth_token(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> AuthToken:
    """Lit et valide le jeton Bearer avant tout accès à la base."""
    if credentials is None:
        raise authentication_required()
    return decode_token(credentials.credentials, settings)


def get_authenticated_user(
    token: Annotated[AuthToken, Depends(get_auth_token)],
    session: Annotated[Session, Depends(get_db)],
    settings: Annotated[Settings, Depends(get_settings)],
) -> User:
    """Charge le compte authentifié et vérifie son état actuel."""
    user = session.get(User, token.subject)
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
    if token.password_change_only != bool(user.must_change_password):
        raise authentication_required()
    if token.session_version != (user.session_version or 0):
        raise authentication_required()
    return user


def get_current_user(user: Annotated[User, Depends(get_authenticated_user)]) -> User:
    """Exige un mot de passe personnel avant l’accès aux fonctionnalités."""
    if user.must_change_password:
        raise ApiError(
            HTTPStatus.FORBIDDEN,
            "Choisis ton nouveau mot de passe avant de continuer.",
            "PASSWORD_CHANGE_REQUIRED",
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


def require_super_admin(user: Annotated[User, Depends(require_admin)]) -> User:
    """Réserve la gestion des administrateurs au super administrateur."""
    if not user.is_super_admin:
        raise ApiError(
            HTTPStatus.FORBIDDEN,
            "Cette action est réservée au Super administrateur.",
            "SUPER_ADMIN_REQUIRED",
        )
    return user
