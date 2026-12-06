"""Routes de connexion de développement et de consultation du profil."""

from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .config import Settings
from .db import get_db
from .dependencies import get_current_user, get_settings
from .errors import ApiError, ErrorResponse
from .models import User, UserRole
from .security import issue_token, signing_key

AUTH_PREFIX = "/auth"
AUTH_TAG = "auth"
UTF8_JSON_MEDIA_TYPE = "application/json; charset=utf-8"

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


class TokenResponse(BaseModel):
    """Retourne un jeton à envoyer dans l’en-tête Authorization."""

    access_token: str
    token_type: Literal["bearer"] = "bearer"


class UserResponse(BaseModel):
    """Identité courante à afficher dans le frontend."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    name: str | None
    first_name: str | None
    role: UserRole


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


@router.get(
    "/me",
    response_model=UserResponse,
    responses={
        HTTPStatus.UNAUTHORIZED: {"model": ErrorResponse},
        HTTPStatus.FORBIDDEN: {"model": ErrorResponse},
        HTTPStatus.SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
)
def me(user: Annotated[User, Depends(get_current_user)]) -> JSONResponse:
    """Retourne le profil du compte authentifié."""
    profile = UserResponse.model_validate(user)
    return JSONResponse(
        profile.model_dump(mode="json"), media_type=UTF8_JSON_MEDIA_TYPE
    )
