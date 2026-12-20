"""Demande et utilisation d’un lien de récupération du mot de passe."""

import logging
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from http import HTTPStatus
from secrets import token_urlsafe
from typing import Annotated

from fastapi import APIRouter, Depends, Response
from pydantic import Field, SecretStr
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .academic_email import academic_email
from .auth import AUTH_PREFIX, AUTH_TAG, PasswordChangeRequest
from .config import Settings
from .db import get_db
from .dependencies import get_settings
from .errors import ApiError, ErrorResponse
from .local_accounts import replace_local_password
from .models import User, password_reset_requests
from .registration import RegistrationEmail, academic_recipient
from .registration_mail import mail_sender, send_password_reset

RESET_TOKEN_BYTES = 32
RESET_TOKEN_LENGTH = 43
RESET_VALIDITY_MINUTES = 30
RESET_RESEND_DELAY = timedelta(minutes=1)

logger = logging.getLogger(__name__)
router = APIRouter(prefix=f"{AUTH_PREFIX}/password", tags=[AUTH_TAG])


class ResetPasswordRequest(PasswordChangeRequest):
    """Lien temporaire et nouveau mot de passe personnel."""

    token: SecretStr = Field(
        min_length=RESET_TOKEN_LENGTH, max_length=RESET_TOKEN_LENGTH
    )


def token_hash(token: str) -> str:
    """Calcule l’empreinte du secret de récupération."""
    return sha256(token.encode("utf-8")).hexdigest()


def reserve_reset_token(
    session: Session, user: User, token: str, now: datetime
) -> bool:
    """Réserve un lien par compte avec un délai entre deux envois."""
    requests = password_reset_requests
    values = {
        "token_hash": token_hash(token),
        "sent_at": now,
        "expires_at": now + timedelta(minutes=RESET_VALIDITY_MINUTES),
    }
    reservation = (
        insert(requests)
        .values(user_id=user.id, **values)
        .on_conflict_do_update(
            index_elements=[requests.c.user_id],
            set_=values,
            where=requests.c.sent_at <= now - RESET_RESEND_DELAY,
        )
        .returning(requests.c.user_id)
    )
    return session.scalar(reservation) is not None


@router.post(
    "/forgot",
    status_code=HTTPStatus.ACCEPTED,
    response_class=Response,
    responses={
        HTTPStatus.UNPROCESSABLE_ENTITY: {"model": ErrorResponse},
        HTTPStatus.SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
)
def request_password_reset(
    payload: RegistrationEmail,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db)],
) -> Response:
    """Adresse un lien au compte académique actif, s’il existe."""
    recipient = academic_recipient(payload.email, settings)
    sender = mail_sender(settings)
    accepted = Response(
        status_code=HTTPStatus.ACCEPTED, headers={"Cache-Control": "no-store"}
    )
    user = session.scalar(
        select(User)
        .where(
            User.email == recipient.addr_spec,
            User.is_active,
            User.password_hash.is_not(None),
        )
        .with_for_update()
    )
    if user is None:
        return accepted
    token = token_urlsafe(RESET_TOKEN_BYTES)
    if not reserve_reset_token(session, user, token, datetime.now(UTC)):
        return accepted
    try:
        send_password_reset(settings, sender, recipient, token, RESET_VALIDITY_MINUTES)
        session.commit()
    except ApiError:
        # Le même résultat public évite de révéler l’existence du compte.
        session.rollback()
        logger.warning("Le relais a refusé l’envoi d’un lien de récupération.")
    return accepted


def invalid_reset() -> ApiError:
    """Présente un refus commun pour les liens inconnus, expirés ou utilisés."""
    return ApiError(
        HTTPStatus.FORBIDDEN,
        "Ce lien de récupération est invalide ou a expiré. Demande un nouveau lien.",
        "INVALID_RESET_LINK",
    )


@router.post(
    "/reset",
    status_code=HTTPStatus.NO_CONTENT,
    response_class=Response,
    responses={
        HTTPStatus.FORBIDDEN: {"model": ErrorResponse},
        HTTPStatus.UNPROCESSABLE_ENTITY: {"model": ErrorResponse},
        HTTPStatus.SERVICE_UNAVAILABLE: {"model": ErrorResponse},
    },
)
def reset_password(
    payload: ResetPasswordRequest,
    settings: Annotated[Settings, Depends(get_settings)],
    session: Annotated[Session, Depends(get_db)],
) -> Response:
    """Consomme un lien valide et révoque les anciennes sessions."""
    requests = password_reset_requests
    digest = token_hash(payload.token.get_secret_value())
    user_id = session.scalar(
        select(requests.c.user_id).where(requests.c.token_hash == digest)
    )
    if user_id is None:
        raise invalid_reset()
    user = session.get(User, user_id, with_for_update=True, populate_existing=True)
    if (
        user is None
        or not user.is_active
        or user.password_hash is None
        or academic_email(user.email, settings) is None
    ):
        raise invalid_reset()
    valid = session.scalar(
        select(requests.c.user_id).where(
            requests.c.user_id == user.id,
            requests.c.token_hash == digest,
            requests.c.expires_at > datetime.now(UTC),
        )
    )
    if valid is None:
        raise invalid_reset()
    replace_local_password(session, user, payload.password.get_secret_value())
    session.commit()
    return Response(
        status_code=HTTPStatus.NO_CONTENT, headers={"Cache-Control": "no-store"}
    )
