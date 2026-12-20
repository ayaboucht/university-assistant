"""Administration des comptes académiques et de leur accès à l’assistant."""

from datetime import datetime
from http import HTTPStatus
from typing import Annotated, Self
from uuid import UUID

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, model_validator
from sqlalchemy import delete, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .academic_email import academic_email
from .config import Settings
from .db import get_db
from .dependencies import get_settings, require_admin, require_super_admin
from .errors import ApiError, ErrorResponse
from .models import (
    Conversation,
    Document,
    User,
    UserRole,
    account_access_requests,
    password_reset_requests,
    registration_invitations,
    student_registration_codes,
)

router = APIRouter(
    prefix="/admin/users",
    tags=["admin"],
    responses={
        HTTPStatus.UNAUTHORIZED: {"model": ErrorResponse},
        HTTPStatus.FORBIDDEN: {"model": ErrorResponse},
        HTTPStatus.SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
)

ACCOUNT_ERRORS = {
    HTTPStatus.NOT_FOUND: {"model": ErrorResponse},
    HTTPStatus.CONFLICT: {"model": ErrorResponse},
    HTTPStatus.UNPROCESSABLE_ENTITY: {"model": ErrorResponse},
}


class AdminAccountResponse(BaseModel):
    """Informations nécessaires à la gestion des comptes académiques."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    email: str
    role: UserRole
    is_active: bool
    is_super_admin: bool
    created_at: datetime
    last_login_at: datetime | None
    must_change_password: bool
    created_by_invitation: bool
    can_resend_credentials: bool


class AccountUpdate(BaseModel):
    """Modification du rôle ou de l’état d’un compte."""

    model_config = ConfigDict(extra="forbid")

    role: UserRole | None = None
    is_active: bool | None = None

    @model_validator(mode="after")
    def validate_changes(self) -> Self:
        """Exige au moins une valeur concrète à modifier."""
        changes = self.model_dump(exclude_unset=True)
        if not changes or None in changes.values():
            raise ValueError("Indique un rôle ou un état valide.")
        return self


@router.get("")
def list_accounts(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db)],
    _admin: Annotated[User, Depends(require_admin)],
) -> list[AdminAccountResponse]:
    """Liste les comptes académiques, y compris ceux qui sont désactivés."""
    users = session.scalars(select(User).order_by(User.created_at.desc(), User.id))
    response.headers["Cache-Control"] = "no-store"
    return [
        AdminAccountResponse.model_validate(user)
        for user in users
        if academic_email(user.email, settings) is not None
    ]


def lock_managed_account(
    session: Session, settings: Settings, admin_id: UUID, user_id: UUID
) -> tuple[User, list[User]]:
    """Verrouille la cible et les administrateurs dans un ordre déterministe."""
    query = (
        select(User)
        .where(or_(User.id == user_id, User.role == UserRole.ADMIN))
        .order_by(User.id)
        .with_for_update()
        .execution_options(populate_existing=True)
    )
    users = list(session.scalars(query))
    actor = next((user for user in users if user.id == admin_id), None)
    if (
        actor is None
        or actor.role != UserRole.ADMIN
        or not actor.is_active
        or actor.must_change_password
    ):
        raise ApiError(
            HTTPStatus.FORBIDDEN,
            "Cette action exige un compte administrateur actif.",
            "ADMIN_REQUIRED",
        )
    target = next((user for user in users if user.id == user_id), None)
    if target is None or academic_email(target.email, settings) is None:
        raise ApiError(HTTPStatus.NOT_FOUND, "Compte introuvable.", "ACCOUNT_NOT_FOUND")
    if target.id == admin_id:
        raise ApiError(
            HTTPStatus.CONFLICT,
            "Un autre administrateur doit gérer ton propre compte.",
            "SELF_ACCOUNT_PROTECTED",
        )
    if target.is_super_admin:
        raise ApiError(
            HTTPStatus.CONFLICT,
            "Le compte Super administrateur est protégé.",
            "SUPER_ADMIN_PROTECTED",
        )
    if target.role == UserRole.ADMIN:
        require_super_admin(actor)
    return target, users


def protect_last_admin(
    target: User, locked_users: list[User], settings: Settings
) -> None:
    """Garantit la présence d’un administrateur académique actif."""
    if target.role != UserRole.ADMIN or not target.is_active:
        return
    has_other_admin = any(
        user.id != target.id
        and user.role == UserRole.ADMIN
        and user.is_active
        and academic_email(user.email, settings) is not None
        for user in locked_users
    )
    if not has_other_admin:
        raise ApiError(
            HTTPStatus.CONFLICT,
            "L’application doit conserver au moins un administrateur académique actif.",
            "LAST_ADMIN_REQUIRED",
        )


@router.patch("/{user_id}", responses=ACCOUNT_ERRORS)
def update_account(
    user_id: UUID,
    payload: AccountUpdate,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_admin)],
) -> AdminAccountResponse:
    """Modifie les droits et l’état du compte sélectionné."""
    target, locked_users = lock_managed_account(session, settings, admin.id, user_id)
    if payload.role == UserRole.ADMIN:
        require_super_admin(admin)
    if payload.role == UserRole.STUDENT or payload.is_active is False:
        protect_last_admin(target, locked_users, settings)
    if payload.role is not None:
        target.role = payload.role
    if payload.is_active is not None:
        if target.is_active and not payload.is_active:
            target.session_version += 1
            session.execute(
                delete(password_reset_requests).where(
                    password_reset_requests.c.user_id == target.id
                )
            )
        target.is_active = payload.is_active
    profile = AdminAccountResponse.model_validate(target)
    session.commit()
    response.headers["Cache-Control"] = "no-store"
    return profile


@router.delete(
    "/{user_id}",
    status_code=HTTPStatus.NO_CONTENT,
    response_class=Response,
    responses=ACCOUNT_ERRORS,
)
def delete_account(
    user_id: UUID,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_admin)],
) -> Response:
    """Supprime le compte et son historique en préservant le corpus partagé."""
    target, locked_users = lock_managed_account(session, settings, admin.id, user_id)
    protect_last_admin(target, locked_users, settings)
    has_documents = session.scalar(
        select(select(Document.id).where(Document.uploaded_by == target.id).exists())
    )
    if has_documents:
        raise ApiError(
            HTTPStatus.CONFLICT,
            "Ce compte a importé des documents. Tu peux le désactiver pour conserver leur historique.",
            "ACCOUNT_HAS_DOCUMENTS",
        )
    try:
        session.execute(delete(Conversation).where(Conversation.user_id == target.id))
        for table in (
            account_access_requests,
            registration_invitations,
            student_registration_codes,
        ):
            session.execute(delete(table).where(table.c.email == target.email))
        session.delete(target)
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise ApiError(
            HTTPStatus.CONFLICT,
            "Ce compte est lié à des données qui empêchent sa suppression.",
            "ACCOUNT_IN_USE",
        ) from error
    return Response(status_code=HTTPStatus.NO_CONTENT)
