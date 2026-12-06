"""Inscription académique et gestion des invitations par les admins."""

from datetime import UTC, datetime, timedelta
from email.errors import MessageError
from email.headerregistry import Address
from hashlib import sha256
from http import HTTPStatus
from secrets import compare_digest, token_urlsafe
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .academic_email import EMAIL_MAX_LENGTH, academic_email, configured_values
from .auth import AUTH_PREFIX, AUTH_TAG, TokenResponse, UserResponse
from .config import DEVELOPMENT_ENV, Settings
from .db import get_db
from .dependencies import get_settings, require_admin
from .errors import ApiError, ErrorResponse
from .local_accounts import ExistingAccountError, create_local_account
from .models import (
    User,
    UserRole,
    registration_invitations,
    registration_setup,
    student_registration_codes,
)
from .passwords import PASSWORD_MAX_LENGTH, PASSWORD_MIN_LENGTH
from .registration_mail import mail_sender, send_registration_code
from .security import issue_token, signing_key

CODE_ENTROPY_BYTES = 32
CODE_LENGTH = 43
INVITATION_DURATION = timedelta(days=7)
EMAIL_CODE_DURATION = timedelta(minutes=15)
EMAIL_CODE_RESEND_DELAY = timedelta(minutes=1)
FIRST_ADMIN_SETUP = "first_local_admin"

router = APIRouter()
EmailField = Annotated[str, Field(min_length=1, max_length=EMAIL_MAX_LENGTH)]


class RegistrationEmail(BaseModel):
    """Adresse académique fournie pour l’inscription."""

    model_config = ConfigDict(extra="forbid")

    email: EmailField


class RegistrationRequest(RegistrationEmail):
    """Identifiants choisis par la personne qui s’inscrit."""

    password: SecretStr = Field(
        min_length=PASSWORD_MIN_LENGTH, max_length=PASSWORD_MAX_LENGTH
    )
    code: SecretStr = Field(min_length=CODE_LENGTH, max_length=CODE_LENGTH)


class InvitationRequest(BaseModel):
    """Adresse et rôle choisis par l’admin qui crée l’invitation."""

    model_config = ConfigDict(extra="forbid")

    email: EmailField
    role: UserRole = UserRole.STUDENT


class InvitationResponse(BaseModel):
    """Retourne le code que l’admin transmet à la personne invitée."""

    email: str
    role: UserRole
    code: str
    expires_at: datetime


def academic_address(email: str, settings: Settings) -> str:
    """Retourne l’adresse normalisée ou un refus explicite."""
    address = academic_email(email, settings)
    if address is None:
        raise ApiError(
            HTTPStatus.UNPROCESSABLE_ENTITY,
            "Saisis une adresse académique autorisée.",
            "ACADEMIC_ADDRESS_REQUIRED",
        )
    return address


def code_hash(code: str) -> str:
    """Calcule l’empreinte du code avant stockage ou comparaison."""
    return sha256(code.encode("utf-8")).hexdigest()


def invalid_invitation() -> ApiError:
    """Retourne un refus commun aux codes inconnus, expirés et utilisés."""
    return ApiError(
        HTTPStatus.FORBIDDEN,
        "Ce code est invalide, a expiré ou a déjà été utilisé pour cette adresse.",
        "INVALID_INVITATION",
    )


def account_exists() -> ApiError:
    """Signale qu’une adresse est déjà associée à un compte."""
    return ApiError(
        HTTPStatus.CONFLICT,
        "Un compte existe déjà pour cette adresse.",
        "ACCOUNT_EXISTS",
    )


def claim_first_admin(session: Session, now: datetime) -> UserRole:
    """Réserve l’initialisation dans la transaction qui crée le compte."""
    active_admin = select(User.id).where(
        User.role == UserRole.ADMIN, User.is_active, User.password_hash.is_not(None)
    )
    if session.scalar(select(active_admin.exists())):
        raise invalid_invitation()
    claim = (
        insert(registration_setup)
        .values(name=FIRST_ADMIN_SETUP, claimed_at=now)
        .on_conflict_do_nothing()
        .returning(registration_setup.c.name)
    )
    if session.scalar(claim) is None:
        raise invalid_invitation()
    return UserRole.ADMIN


def claim_invitation(
    session: Session, settings: Settings, address: str, code: str, now: datetime
) -> UserRole | None:
    """Consomme le code associé à l’adresse et récupère le rôle enregistré."""
    submitted_hash = code_hash(code)
    if (
        settings.env == DEVELOPMENT_ENV
        and settings.admin_setup_code
        and compare_digest(
            submitted_hash, code_hash(settings.admin_setup_code.get_secret_value())
        )
    ):
        return claim_first_admin(session, now)
    invitation = (
        update(registration_invitations)
        .where(
            registration_invitations.c.email == address,
            registration_invitations.c.code_hash == submitted_hash,
            registration_invitations.c.expires_at > now,
            registration_invitations.c.used_at.is_(None),
        )
        .values(used_at=now)
        .returning(registration_invitations.c.role)
    )
    return session.scalar(invitation)


def claim_email_code(session: Session, address: str, code: str, now: datetime) -> None:
    """Consomme le code valide que cette adresse a reçu par e-mail."""
    claim = (
        delete(student_registration_codes)
        .where(
            student_registration_codes.c.email == address,
            student_registration_codes.c.code_hash == code_hash(code),
            student_registration_codes.c.expires_at > now,
        )
        .returning(student_registration_codes.c.email)
    )
    if session.scalar(claim) is None:
        raise invalid_invitation()


def reserve_email_code(
    session: Session, address: str, code: str, now: datetime
) -> bool:
    """Réserve un envoi en limitant la cadence pour une même adresse."""
    values = {
        "code_hash": code_hash(code),
        "sent_at": now,
        "expires_at": now + EMAIL_CODE_DURATION,
    }
    reservation = (
        insert(student_registration_codes)
        .values(email=address, **values)
        .on_conflict_do_update(
            index_elements=[student_registration_codes.c.email],
            set_=values,
            where=student_registration_codes.c.sent_at <= now - EMAIL_CODE_RESEND_DELAY,
        )
        .returning(student_registration_codes.c.email)
    )
    return session.scalar(reservation) is not None


@router.post(
    f"{AUTH_PREFIX}/register/code",
    tags=[AUTH_TAG],
    status_code=HTTPStatus.ACCEPTED,
    responses={
        HTTPStatus.UNPROCESSABLE_ENTITY: {"model": ErrorResponse},
        HTTPStatus.SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
)
def request_registration_code(
    payload: RegistrationEmail,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db)],
) -> Response:
    """Envoie un code temporaire à une boîte académique qui peut s’inscrire."""
    address = academic_address(payload.email, settings)
    try:
        recipient = Address(addr_spec=address)
        if recipient.addr_spec != address:
            raise ValueError("Adresse non canonique.")
    except (MessageError, ValueError) as error:
        raise ApiError(
            HTTPStatus.UNPROCESSABLE_ENTITY,
            "Saisis une adresse académique valide.",
            "ACADEMIC_ADDRESS_REQUIRED",
        ) from error
    sender = mail_sender(settings)
    response = Response(
        status_code=HTTPStatus.ACCEPTED, headers={"Cache-Control": "no-store"}
    )
    if session.scalar(select(User.id).where(User.email == address)) is not None:
        return response
    code = token_urlsafe(CODE_ENTROPY_BYTES)
    if reserve_email_code(session, address, code, datetime.now(UTC)):
        send_registration_code(settings, sender, recipient, code)
        session.commit()
    return response


@router.post(
    f"{AUTH_PREFIX}/register",
    tags=[AUTH_TAG],
    status_code=HTTPStatus.CREATED,
    responses={
        HTTPStatus.FORBIDDEN: {"model": ErrorResponse},
        HTTPStatus.CONFLICT: {"model": ErrorResponse},
        HTTPStatus.UNPROCESSABLE_ENTITY: {"model": ErrorResponse},
        HTTPStatus.SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
)
def register(
    payload: RegistrationRequest,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db)],
) -> TokenResponse:
    """Crée le compte après vérification du code et ouvre sa session."""
    key = signing_key(settings)
    address = academic_address(payload.email, settings)
    password = payload.password.get_secret_value()
    code = payload.code.get_secret_value()
    now = datetime.now(UTC)
    role = claim_invitation(session, settings, address, code, now)
    if role is None:
        claim_email_code(session, address, code, now)
        role = (
            UserRole.ADMIN
            if address in configured_values(settings.admin_emails)
            else UserRole.STUDENT
        )
    try:
        user_id = create_local_account(
            session, settings, email=address, password=password, role=role
        )
    except ExistingAccountError as error:
        raise account_exists() from error
    except ValueError as error:
        raise ApiError(
            HTTPStatus.UNPROCESSABLE_ENTITY, str(error), "INVALID_PASSWORD"
        ) from error
    user = session.get_one(User, user_id)
    user.last_login_at = now
    token = issue_token(user, settings, key)
    session.commit()
    response.headers["Cache-Control"] = "no-store"
    return TokenResponse(access_token=token)


@router.post(
    "/admin/users/invitations",
    tags=["admin"],
    status_code=HTTPStatus.CREATED,
    responses={
        HTTPStatus.UNAUTHORIZED: {"model": ErrorResponse},
        HTTPStatus.FORBIDDEN: {"model": ErrorResponse},
        HTTPStatus.CONFLICT: {"model": ErrorResponse},
        HTTPStatus.UNPROCESSABLE_ENTITY: {"model": ErrorResponse},
        HTTPStatus.SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
)
def invite_user(
    payload: InvitationRequest,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db)],
    _admin: Annotated[User, Depends(require_admin)],
) -> InvitationResponse:
    """Génère ou renouvelle une invitation liée à une adresse précise."""
    address = academic_address(payload.email, settings)
    if session.scalar(select(User.id).where(User.email == address)) is not None:
        raise account_exists()
    code = token_urlsafe(CODE_ENTROPY_BYTES)
    expires_at = datetime.now(UTC) + INVITATION_DURATION
    values = {
        "code_hash": code_hash(code),
        "role": payload.role,
        "expires_at": expires_at,
    }
    invitation = (
        insert(registration_invitations)
        .values(email=address, **values)
        .on_conflict_do_update(
            index_elements=[registration_invitations.c.email],
            set_=values,
            where=registration_invitations.c.used_at.is_(None),
        )
        .returning(registration_invitations.c.email)
    )
    if session.scalar(invitation) is None:
        raise account_exists()
    session.commit()
    response.headers["Cache-Control"] = "no-store"
    return InvitationResponse(
        email=address, role=payload.role, code=code, expires_at=expires_at
    )


@router.post(
    "/admin/users/promotions",
    tags=["admin"],
    responses={
        HTTPStatus.UNAUTHORIZED: {"model": ErrorResponse},
        HTTPStatus.FORBIDDEN: {"model": ErrorResponse},
        HTTPStatus.NOT_FOUND: {"model": ErrorResponse},
        HTTPStatus.UNPROCESSABLE_ENTITY: {"model": ErrorResponse},
        HTTPStatus.SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
)
def promote_user(
    payload: RegistrationEmail,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db)],
    _admin: Annotated[User, Depends(require_admin)],
) -> UserResponse:
    """Donne les droits admin à un compte académique actif existant."""
    address = academic_address(payload.email, settings)
    promotion = (
        update(User)
        .where(User.email == address, User.is_active)
        .values(role=UserRole.ADMIN)
        .returning(User)
    )
    user = session.scalar(promotion)
    if user is None:
        raise ApiError(
            HTTPStatus.NOT_FOUND,
            "Aucun compte actif ne correspond à cette adresse.",
            "ACTIVE_ACCOUNT_NOT_FOUND",
        )
    profile = UserResponse.model_validate(user)
    session.commit()
    return profile
