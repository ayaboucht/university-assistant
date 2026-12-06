"""Création et authentification des comptes académiques locaux."""

from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .academic_email import academic_email
from .config import Settings
from .models import User, UserRole
from .passwords import hash_password, verify_password

MAX_FAILED_ATTEMPTS = 5
LOCK_DURATION = timedelta(minutes=5)


class ExistingAccountError(ValueError):
    """Signale qu’un compte utilise déjà l’adresse choisie."""


def create_local_account(
    session: Session,
    settings: Settings,
    *,
    email: str,
    password: str,
    role: UserRole,
    name: str | None = None,
    first_name: str | None = None,
) -> UUID:
    """Crée un compte avec son rôle sans modifier un compte existant."""
    address = academic_email(email, settings)
    if address is None:
        raise ValueError("Saisis une adresse académique autorisée.")
    query = (
        insert(User)
        .values(
            email=address,
            password_hash=hash_password(password),
            role=role,
            name=name,
            first_name=first_name,
        )
        .on_conflict_do_nothing(index_elements=[User.email])
        .returning(User.id)
    )
    user_id = session.scalar(query)
    if user_id is None:
        raise ExistingAccountError("Un compte existe déjà pour cette adresse.")
    return user_id


def password_user(
    session: Session, settings: Settings, email: str, password: str
) -> User | None:
    """Vérifie le compte local et limite les tentatives infructueuses."""
    address = academic_email(email, settings)
    user = (
        session.scalar(select(User).where(User.email == address).with_for_update())
        if address is not None
        else None
    )
    if user is None or not user.is_active or user.password_hash is None:
        verify_password(password, None)
        return None

    now = datetime.now(UTC)
    locked_until = user.password_locked_until
    if locked_until is not None:
        if locked_until.replace(tzinfo=locked_until.tzinfo or UTC) > now:
            verify_password(password, None)
            return None
        user.failed_password_attempts = 0
        user.password_locked_until = None

    if not verify_password(password, user.password_hash):
        user.failed_password_attempts += 1
        if user.failed_password_attempts >= MAX_FAILED_ATTEMPTS:
            user.password_locked_until = now + LOCK_DURATION
        session.commit()
        return None

    user.failed_password_attempts = 0
    user.last_login_at = now
    return user
