"""Routes de connexion et de consultation du profil."""

from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .academic_email import EMAIL_MAX_LENGTH
from .config import Settings
from .db import get_db
from .dependencies import get_authenticated_user, get_current_user, get_settings
from .errors import ApiError, ErrorResponse
from .local_accounts import (
    lock_password_account,
    password_user,
    replace_local_password,
    verify_local_password,
)
from .models import User, UserRole
from .passwords import (
    PASSWORD_MAX_LENGTH,
    PASSWORD_MIN_LENGTH,
)
from .security import issue_token, signing_key

AUTH_PREFIX = "/auth"
AUTH_TAG = "auth"

router = APIRouter(prefix=AUTH_PREFIX, tags=[AUTH_TAG])
dev_router = APIRouter(prefix=AUTH_PREFIX, tags=[AUTH_TAG])


@dataclass(frozen=True)
class DevAccount:
    """Identité fictive réservée au développement."""

    email: str
    name: str
    first_name: str


DEV_ACCOUNTS = {
    UserRole.STUDENT: DevAccount(
        "dev-student@example.test", "Étudiant de test", "Étudiant"
    ),
    UserRole.ADMIN: DevAccount("dev-admin@example.test", "Admin de test", "Admin"),
}


class DevLoginRequest(BaseModel):
    """Sélectionne un compte de développement par son rôle."""

    role: UserRole


class PasswordLoginRequest(BaseModel):
    """Identifiants saisis dans le formulaire de connexion locale."""

    email: str = Field(min_length=1, max_length=EMAIL_MAX_LENGTH)
    password: SecretStr = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)


class TokenResponse(BaseModel):
    """Retourne un jeton à envoyer dans l’en-tête Authorization."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"


class PasswordChangeRequest(BaseModel):
    """Nouveau mot de passe choisi lors de la première connexion."""

    model_config = ConfigDict(extra="forbid")
    password: SecretStr = Field(
        min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH
    )


class CurrentPasswordChangeRequest(PasswordChangeRequest):
    """Ancien et nouveau mots de passe d’un utilisateur connecté."""

    current_password: SecretStr = Field(min_length=1, max_length=PASSWORD_MAX_LENGTH)


class UserResponse(BaseModel):
    """Identité courante à afficher dans le frontend."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    name: str | None
    first_name: str | None
    role: UserRole
    must_change_password: bool
    is_super_admin: bool


def get_dev_user(role: UserRole, session: Session) -> User:
    """Crée une seule fois le compte fictif et met à jour sa connexion."""
    account = DEV_ACCOUNTS[role]
    seed = insert(User).values(
        email=account.email, name=account.name, first_name=account.first_name, role=role
    )
    session.execute(seed.on_conflict_do_nothing(index_elements=[User.email]))
    user = session.scalar(
        select(User).where(User.email == account.email).with_for_update()
    )
    if (
        user is None
        or not user.is_active
        or user.role != role
        or user.microsoft_oid is not None
    ):
        raise ApiError(
            HTTPStatus.FORBIDDEN,
            "Ce compte de développement est indisponible.",
            "DEV_ACCOUNT_UNAVAILABLE",
        )
    user.last_login_at = datetime.now(UTC)
    return user


@dev_router.post(
    "/dev-login",
    responses={
        HTTPStatus.FORBIDDEN: {"model": ErrorResponse},
        HTTPStatus.SERVICE_UNAVAILABLE: {"model": ErrorResponse},
        HTTPStatus.UNPROCESSABLE_ENTITY: {"model": ErrorResponse},
    },
)
def dev_login(
    payload: DevLoginRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db)],
) -> TokenResponse:
    """Connecte le compte fictif correspondant au rôle demandé."""
    key = signing_key(settings)
    user = get_dev_user(payload.role, session)
    access_token = issue_token(user, settings, key)
    session.commit()
    return TokenResponse(access_token=access_token)


@router.post(
    "/login",
    responses={
        HTTPStatus.UNAUTHORIZED: {"model": ErrorResponse},
        HTTPStatus.SERVICE_UNAVAILABLE: {"model": ErrorResponse},
        HTTPStatus.UNPROCESSABLE_ENTITY: {"model": ErrorResponse},
    },
)
def login(
    payload: PasswordLoginRequest,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db)],
) -> TokenResponse:
    """Authentifie un compte créé par l’équipe et renvoie son JWT."""
    key = signing_key(settings)
    user = password_user(
        session, settings, payload.email, payload.password.get_secret_value()
    )
    if user is None:
        raise ApiError(
            HTTPStatus.UNAUTHORIZED,
            "Adresse académique ou mot de passe incorrect. Après plusieurs essais, attends quelques minutes.",
            "INVALID_CREDENTIALS",
        )
    token = issue_token(user, settings, key)
    session.commit()
    response.headers["Cache-Control"] = "no-store"
    return TokenResponse(access_token=token)


@router.get(
    "/me",
    responses={
        HTTPStatus.UNAUTHORIZED: {"model": ErrorResponse},
        HTTPStatus.FORBIDDEN: {"model": ErrorResponse},
        HTTPStatus.SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
)
def me(user: Annotated[User, Depends(get_authenticated_user)]) -> UserResponse:
    """Retourne le profil du compte authentifié."""
    return UserResponse.model_validate(user)


@router.post(
    "/change-password",
    responses={
        HTTPStatus.UNAUTHORIZED: {"model": ErrorResponse},
        HTTPStatus.FORBIDDEN: {"model": ErrorResponse},
        HTTPStatus.UNPROCESSABLE_ENTITY: {"model": ErrorResponse},
        HTTPStatus.SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
)
def change_password(
    payload: PasswordChangeRequest,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_authenticated_user)],
) -> TokenResponse:
    """Remplace le mot de passe provisoire et ouvre une session normale."""
    current = lock_password_account(session, user)
    if not current.must_change_password:
        raise ApiError(
            HTTPStatus.FORBIDDEN,
            "Ce compte a déjà choisi son mot de passe.",
            "PASSWORD_ALREADY_CHANGED",
        )
    key = signing_key(settings)
    replace_local_password(session, current, payload.password.get_secret_value())
    token = issue_token(current, settings, key)
    session.commit()
    response.headers["Cache-Control"] = "no-store"
    return TokenResponse(access_token=token)


@router.post(
    "/password/change",
    responses={
        HTTPStatus.UNAUTHORIZED: {"model": ErrorResponse},
        HTTPStatus.FORBIDDEN: {"model": ErrorResponse},
        HTTPStatus.UNPROCESSABLE_ENTITY: {"model": ErrorResponse},
        HTTPStatus.SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
)
def change_personal_password(
    payload: CurrentPasswordChangeRequest,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db)],
    user: Annotated[User, Depends(get_current_user)],
) -> TokenResponse:
    """Change le mot de passe après vérification du secret actuel."""
    current = lock_password_account(session, user)
    if not verify_local_password(
        session, current, payload.current_password.get_secret_value()
    ):
        raise ApiError(
            HTTPStatus.FORBIDDEN,
            "Mot de passe actuel incorrect ou temporairement bloqué.",
            "INVALID_CURRENT_PASSWORD",
        )
    key = signing_key(settings)
    replace_local_password(session, current, payload.password.get_secret_value())
    token = issue_token(current, settings, key)
    session.commit()
    response.headers["Cache-Control"] = "no-store"
    return TokenResponse(access_token=token)
