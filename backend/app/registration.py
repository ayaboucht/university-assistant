"""Demandes d’accès et création des comptes académiques par les admins."""

from datetime import UTC, datetime, timedelta
from email.errors import MessageError
from email.headerregistry import Address
from http import HTTPStatus
from secrets import token_urlsafe
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .academic_email import EMAIL_MAX_LENGTH, academic_email
from .auth import AUTH_PREFIX, AUTH_TAG, UserResponse
from .config import Settings
from .db import get_db
from .dependencies import get_settings, require_admin, require_super_admin
from .errors import ApiError, ErrorResponse
from .excel_import import parse_students_file
from .local_accounts import ExistingAccountError, create_local_account
from .models import User, UserRole, account_access_requests, password_reset_requests
from .passwords import hash_password
from .registration_mail import mail_sender, send_access_request, send_credentials

TEMPORARY_PASSWORD_BYTES = 9
REQUEST_RESEND_DELAY = timedelta(minutes=5)
INVITATION_ERRORS = {
    HTTPStatus.UNAUTHORIZED: {"model": ErrorResponse},
    HTTPStatus.FORBIDDEN: {"model": ErrorResponse},
    HTTPStatus.CONFLICT: {"model": ErrorResponse},
    HTTPStatus.UNPROCESSABLE_ENTITY: {"model": ErrorResponse},
    HTTPStatus.SERVICE_UNAVAILABLE: {"model": ErrorResponse},
}

router = APIRouter()


class RegistrationEmail(BaseModel):
    """Adresse académique fournie pour une demande ou une invitation."""

    model_config = ConfigDict(extra="forbid")
    email: str = Field(min_length=1, max_length=EMAIL_MAX_LENGTH)


class InvitationRequest(RegistrationEmail):
    """Adresse académique et rôle choisis par l’administrateur."""

    role: UserRole = UserRole.STUDENT


class InvitedUserResponse(BaseModel):
    """Présente un compte créé par un administrateur."""

    model_config = ConfigDict(from_attributes=True)
    id: UUID
    email: str
    role: UserRole
    created_at: datetime
    can_resend_credentials: bool


class AccessRequestItem(BaseModel):
    """Demande d’accès en attente de traitement par un administrateur."""

    email: str
    requested_at: datetime


class BulkImportError(BaseModel):
    """Erreur rencontrée sur une ligne lors d’un import Excel."""

    row: int
    email: str
    detail: str


class BulkImportResponse(BaseModel):
    """Résumé d’un import en masse de comptes étudiants."""

    created: int
    skipped: int
    errors: list[BulkImportError]
    created_emails: list[str]


def academic_address(email: str, settings: Settings) -> str:
    """Retourne l’adresse normalisée ou un refus explicite."""
    address = academic_email(email, settings)
    if address is None:
        raise invalid_recipient()
    return address


def academic_recipient(email: str, settings: Settings) -> Address:
    """Valide l’adresse académique d’un seul destinataire SMTP."""
    address = academic_address(email, settings)
    try:
        recipient = Address(addr_spec=address)
        if recipient.addr_spec == address:
            return recipient
    except (MessageError, ValueError) as error:
        raise invalid_recipient() from error
    raise invalid_recipient()


def invalid_recipient() -> ApiError:
    """Signale une adresse académique invalide."""
    return ApiError(
        HTTPStatus.UNPROCESSABLE_ENTITY,
        "Saisis une adresse académique valide et autorisée.",
        "ACADEMIC_ADDRESS_REQUIRED",
    )


def account_exists() -> ApiError:
    """Signale qu’une adresse est déjà associée à un compte."""
    return ApiError(
        HTTPStatus.CONFLICT,
        "Un compte existe déjà pour cette adresse.",
        "ACCOUNT_EXISTS",
    )


def reserve_access_request(session: Session, address: str, now: datetime) -> bool:
    """Limite les demandes répétées pour une même adresse."""
    requests = account_access_requests
    reservation = (
        insert(requests)
        .values(email=address, requested_at=now)
        .on_conflict_do_update(
            index_elements=[requests.c.email],
            set_={"requested_at": now},
            where=requests.c.requested_at <= now - REQUEST_RESEND_DELAY,
        )
        .returning(requests.c.email)
    )
    return session.scalar(reservation) is not None


@router.post(
    f"{AUTH_PREFIX}/access-requests",
    tags=[AUTH_TAG],
    status_code=HTTPStatus.ACCEPTED,
    response_class=Response,
    responses={
        HTTPStatus.UNPROCESSABLE_ENTITY: {"model": ErrorResponse},
        HTTPStatus.SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
)
def request_access(
    payload: RegistrationEmail,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db)],
) -> Response:
    """Transmet une demande au Gmail de l’application."""
    recipient = academic_recipient(payload.email, settings)
    sender = mail_sender(settings)
    response = Response(
        status_code=HTTPStatus.ACCEPTED, headers={"Cache-Control": "no-store"}
    )
    if session.scalar(select(User.id).where(User.email == recipient.addr_spec)):
        return response
    if reserve_access_request(session, recipient.addr_spec, datetime.now(UTC)):
        send_access_request(settings, sender, recipient)
        session.commit()
    return response


@router.post(
    "/admin/users/invitations",
    tags=["admin"],
    status_code=HTTPStatus.CREATED,
    responses=INVITATION_ERRORS,
)
@router.post(
    "/admin/users",
    tags=["admin"],
    status_code=HTTPStatus.CREATED,
    responses=INVITATION_ERRORS,
)
def invite_user(
    payload: InvitationRequest,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_admin)],
) -> InvitedUserResponse:
    """Crée le compte avec le rôle autorisé et envoie ses identifiants provisoires."""
    if payload.role == UserRole.ADMIN:
        require_super_admin(admin)
    recipient = academic_recipient(payload.email, settings)
    sender = mail_sender(settings)
    password = token_urlsafe(TEMPORARY_PASSWORD_BYTES)
    try:
        user_id = create_local_account(
            session,
            settings,
            email=recipient.addr_spec,
            password=password,
            role=payload.role,
            invited=True,
        )
    except ExistingAccountError as error:
        raise account_exists() from error
    user = session.get_one(User, user_id)
    profile = InvitedUserResponse.model_validate(user)
    send_credentials(settings, sender, recipient, password, user.role)
    session.execute(
        delete(account_access_requests).where(
            account_access_requests.c.email == recipient.addr_spec
        )
    )
    session.commit()
    response.headers["Cache-Control"] = "no-store"
    return profile


@router.post(
    "/admin/users/invitations/resend",
    tags=["admin"],
    responses={
        HTTPStatus.UNAUTHORIZED: {"model": ErrorResponse},
        HTTPStatus.FORBIDDEN: {"model": ErrorResponse},
        HTTPStatus.NOT_FOUND: {"model": ErrorResponse},
        HTTPStatus.CONFLICT: {"model": ErrorResponse},
        HTTPStatus.UNPROCESSABLE_ENTITY: {"model": ErrorResponse},
        HTTPStatus.SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
)
def resend_invitation(
    payload: RegistrationEmail,
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db)],
    admin: Annotated[User, Depends(require_admin)],
) -> InvitedUserResponse:
    """Renouvelle les identifiants d’un compte encore en attente de connexion."""
    recipient = academic_recipient(payload.email, settings)
    user = session.scalar(
        select(User).where(User.email == recipient.addr_spec).with_for_update()
    )
    if user is None:
        raise ApiError(
            HTTPStatus.NOT_FOUND,
            "Aucun compte ne correspond à cette adresse.",
            "ACCOUNT_NOT_FOUND",
        )
    if user.role == UserRole.ADMIN:
        require_super_admin(admin)
    if not user.can_resend_credentials:
        raise ApiError(
            HTTPStatus.CONFLICT,
            "Le renvoi est réservé aux comptes invités avant leur première connexion.",
            "CREDENTIALS_RESEND_NOT_ALLOWED",
        )
    sender = mail_sender(settings)
    password = token_urlsafe(TEMPORARY_PASSWORD_BYTES)
    user.password_hash = hash_password(password)
    user.session_version += 1
    user.failed_password_attempts = 0
    user.password_locked_until = None
    session.execute(
        delete(password_reset_requests).where(
            password_reset_requests.c.user_id == user.id
        )
    )
    send_credentials(settings, sender, recipient, password, user.role)
    profile = InvitedUserResponse.model_validate(user)
    session.commit()
    response.headers["Cache-Control"] = "no-store"
    return profile


@router.get(
    "/admin/users/invitations/accepted",
    tags=["admin"],
    responses={
        HTTPStatus.UNAUTHORIZED: {"model": ErrorResponse},
        HTTPStatus.FORBIDDEN: {"model": ErrorResponse},
        HTTPStatus.SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
)
def list_invited_users(
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    _admin: Annotated[User, Depends(require_admin)],
) -> list[InvitedUserResponse]:
    """Liste les comptes créés sur invitation, même avant leur connexion."""
    query = (
        select(User)
        .where(User.created_by_invitation)
        .order_by(User.created_at.desc(), User.id)
    )
    response.headers["Cache-Control"] = "no-store"
    return [InvitedUserResponse.model_validate(user) for user in session.scalars(query)]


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
    _admin: Annotated[User, Depends(require_super_admin)],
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


@router.get(
    "/admin/users/access-requests",
    tags=["admin"],
    responses={
        HTTPStatus.UNAUTHORIZED: {"model": ErrorResponse},
        HTTPStatus.FORBIDDEN: {"model": ErrorResponse},
    },
)
def list_access_requests(
    response: Response,
    session: Annotated[Session, Depends(get_db)],
    _admin: Annotated[User, Depends(require_admin)],
) -> list[AccessRequestItem]:
    """Liste les demandes d’accès en attente (sans compte existant)."""
    query = (
        select(
            account_access_requests.c.email,
            account_access_requests.c.requested_at,
        )
        .where(~account_access_requests.c.email.in_(select(User.email)))
        .order_by(account_access_requests.c.requested_at.desc())
    )
    response.headers["Cache-Control"] = "no-store"
    return [
        AccessRequestItem(email=row.email, requested_at=row.requested_at)
        for row in session.execute(query)
    ]


@router.delete(
    "/admin/users/access-requests",
    status_code=HTTPStatus.NO_CONTENT,
    tags=["admin"],
    responses={
        HTTPStatus.UNAUTHORIZED: {"model": ErrorResponse},
        HTTPStatus.FORBIDDEN: {"model": ErrorResponse},
    },
)
def dismiss_access_request(
    email: str,
    session: Annotated[Session, Depends(get_db)],
    _admin: Annotated[User, Depends(require_admin)],
) -> Response:
    """Supprime une demande d’accès de la liste des notifications."""
    session.execute(
        delete(account_access_requests).where(
            account_access_requests.c.email == email.strip().lower()
        )
    )
    session.commit()
    return Response(status_code=HTTPStatus.NO_CONTENT)


@router.post(
    "/admin/users/import",
    tags=["admin"],
    responses={
        HTTPStatus.UNAUTHORIZED: {"model": ErrorResponse},
        HTTPStatus.FORBIDDEN: {"model": ErrorResponse},
        HTTPStatus.UNPROCESSABLE_ENTITY: {"model": ErrorResponse},
        HTTPStatus.SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
)
async def import_students(
    response: Response,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db)],
    _admin: Annotated[User, Depends(require_admin)],
    file: Annotated[UploadFile, File()],
) -> BulkImportResponse:
    """Importe un fichier Excel/CSV d’étudiants et envoie leurs identifiants."""
    content = await file.read()
    try:
        rows = parse_students_file(file.filename or "", content)
    except ValueError as error:
        raise ApiError(
            HTTPStatus.UNPROCESSABLE_ENTITY,
            str(error),
            "INVALID_IMPORT_FILE",
        ) from error

    sender = mail_sender(settings)
    created_emails: list[str] = []
    skipped = 0
    errors: list[BulkImportError] = []
    seen_in_batch: set[str] = set()

    for row in rows:
        try:
            recipient = academic_recipient(row.email, settings)
        except ApiError as error:
            errors.append(
                BulkImportError(row=row.row_number, email=row.email, detail=str(error))
            )
            continue

        address = recipient.addr_spec
        if address in seen_in_batch:
            skipped += 1
            continue
        seen_in_batch.add(address)

        password = token_urlsafe(TEMPORARY_PASSWORD_BYTES)
        try:
            with session.begin_nested():
                create_local_account(
                    session,
                    settings,
                    email=address,
                    password=password,
                    role=UserRole.STUDENT,
                    invited=True,
                    name=row.name,
                )
                send_credentials(
                    settings, sender, recipient, password, UserRole.STUDENT
                )
                session.execute(
                    delete(account_access_requests).where(
                        account_access_requests.c.email == address
                    )
                )
        except ExistingAccountError:
            skipped += 1
            continue
        except (ApiError, MessageError) as error:
            detail = (
                str(error)
                if isinstance(error, ApiError)
                else "Impossible d’envoyer l’e-mail."
            )
            errors.append(
                BulkImportError(row=row.row_number, email=address, detail=detail)
            )
            continue

        created_emails.append(address)

    session.commit()
    response.headers["Cache-Control"] = "no-store"
    return BulkImportResponse(
        created=len(created_emails),
        skipped=skipped,
        errors=errors,
        created_emails=created_emails,
    )
