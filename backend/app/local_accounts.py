"""Création et authentification des comptes académiques locaux."""

from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import delete, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .academic_email import academic_email
from .config import Settings
from .errors import ApiError
from .models import User, UserRole, password_reset_requests
from .passwords import hash_password, verify_password
from .security import authentication_required

MAX_FAILED_ATTEMPTS = 5
LOCK_DURATION = timedelta(minutes=5)


class ExistingAccountError(ValueError):
    """Signale qu’un compte utilise déjà l’adresse choisie."""


def bootstrap_super_admin(session: Session, user_id: UUID) -> None:
    """Attribue le statut initial une seule fois, même lors de créations concurrentes."""
    existing_super_admin = select(User.id).where(User.is_super_admin).exists()
    try:
        with session.begin_nested():
            session.execute(
                update(User)
                .where(
                    User.id == user_id,
                    User.role == UserRole.ADMIN,
                    User.is_active,
                    ~existing_super_admin,
                )
                .values(is_super_admin=True)
            )
    except IntegrityError:
        # Une création concurrente peut avoir réservé le statut initial.
        if not session.scalar(select(existing_super_admin)):
            raise


def create_local_account(
    session: Session,
    settings: Settings,
    *,
    email: str,
    password: str,
    role: UserRole,
    name: str | None = None,
    first_name: str | None = None,
    invited: bool = False,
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
            must_change_password=invited,
            created_by_invitation=invited,
            name=name,
            first_name=first_name,
        )
        .on_conflict_do_nothing(index_elements=[User.email])
        .returning(User.id)
    )
    user_id = session.scalar(query)
    if user_id is None:
        raise ExistingAccountError("Un compte existe déjà pour cette adresse.")
    if role == UserRole.ADMIN and not invited:
        bootstrap_super_admin(session, user_id)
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
    if not verify_local_password(session, user, password) or user is None:
        return None
    user.last_login_at = datetime.now(UTC)
    return user


def verify_local_password(session: Session, user: User | None, password: str) -> bool:
    """Vérifie le mot de passe avec le verrouillage commun à la connexion."""
    if user is None or not user.is_active or user.password_hash is None:
        verify_password(password, None)
        return False

    now = datetime.now(UTC)
    locked_until = user.password_locked_until
    if locked_until is not None:
        if locked_until.replace(tzinfo=locked_until.tzinfo or UTC) > now:
            verify_password(password, None)
            return False
        user.failed_password_attempts = 0
        user.password_locked_until = None

    if not verify_password(password, user.password_hash):
        user.failed_password_attempts += 1
        if user.failed_password_attempts >= MAX_FAILED_ATTEMPTS:
            user.password_locked_until = now + LOCK_DURATION
        session.commit()
        return False

    user.failed_password_attempts = 0
    return True


def lock_password_account(session: Session, user: User) -> User:
    """Verrouille le compte et contrôle que la session est encore valable."""
    version = user.session_version
    current = session.get(User, user.id, with_for_update=True, populate_existing=True)
    if current is None or current.session_version != version or not current.is_active:
        raise authentication_required()
    return current


def replace_local_password(session: Session, user: User, password: str) -> None:
    """Remplace le secret et invalide les sessions et liens de récupération."""
    if user.password_hash is None:
        raise ApiError(
            HTTPStatus.FORBIDDEN,
            "Ce compte ne dispose pas de mot de passe local.",
            "LOCAL_PASSWORD_REQUIRED",
        )
    if verify_password(password, user.password_hash):
        raise ApiError(
            HTTPStatus.UNPROCESSABLE_ENTITY,
            "Choisis un mot de passe différent du mot de passe actuel.",
            "INVALID_PASSWORD",
        )
    try:
        new_hash = hash_password(password)
    except ValueError as error:
        raise ApiError(
            HTTPStatus.UNPROCESSABLE_ENTITY, str(error), "INVALID_PASSWORD"
        ) from error
    user.password_hash = new_hash
    user.must_change_password = False
    user.failed_password_attempts = 0
    user.password_locked_until = None
    user.session_version += 1
    session.execute(
        delete(password_reset_requests).where(
            password_reset_requests.c.user_id == user.id
        )
    )
