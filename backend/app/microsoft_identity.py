"""Vérification des comptes académiques renvoyés par Microsoft."""

from dataclasses import dataclass
from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from .config import Settings
from .errors import ApiError
from .models import User, UserRole

MICROSOFT_AUTHORITY = "https://login.microsoftonline.com"


@dataclass(frozen=True)
class AcademicIdentity:
    """Identité vérifiée et prête à associer à un compte local."""

    oid: str
    email: str
    name: str | None
    first_name: str | None


def academic_account_required() -> ApiError:
    """Refuse un compte qui ne peut pas accéder à l’application."""
    return ApiError(
        HTTPStatus.FORBIDDEN,
        "Ce compte académique n’est pas autorisé.",
        "ACADEMIC_ACCOUNT_REQUIRED",
    )


def configured_values(values: str) -> set[str]:
    """Lit une liste d’adresses ou de domaines séparés par des virgules."""
    return {item.strip().casefold() for item in values.split(",") if item.strip()}


def claim_text(claims: dict[str, object], key: str) -> str | None:
    """Lit une valeur texte du profil Microsoft."""
    value = claims.get(key)
    return value.strip() or None if isinstance(value, str) else None


def academic_identity(
    claims: dict[str, object], settings: Settings
) -> AcademicIdentity:
    """Vérifie le tenant, l’application cible, l’identité et le domaine."""
    try:
        tenant = str(UUID(settings.ms_tenant_id))
        app_id = str(UUID(settings.ms_client_id))
        oid = str(UUID(claim_text(claims, "oid") or ""))
    except ValueError as error:
        raise academic_account_required() from error
    if (
        claims.get("tid") != tenant
        or claims.get("iss") != f"{MICROSOFT_AUTHORITY}/{tenant}/v2.0"
        or claims.get("aud") != app_id
    ):
        raise academic_account_required()

    address = (
        claim_text(claims, "email") or claim_text(claims, "preferred_username") or ""
    ).casefold()
    username, separator, domain = address.partition("@")
    if (
        not username
        or not separator
        or domain not in configured_values(settings.allowed_domains)
    ):
        raise academic_account_required()

    name = claim_text(claims, "name")
    first_name = claim_text(claims, "given_name") or (name.split()[0] if name else None)
    return AcademicIdentity(oid, address, name, first_name)


def find_academic_user(
    session: Session, identity: AcademicIdentity, settings: Settings
) -> User:
    """Crée ou réutilise le compte local sans remplacer une identité déjà liée."""
    is_admin = identity.email in configured_values(settings.admin_emails)
    session.execute(
        insert(User)
        .values(
            email=identity.email,
            name=identity.name,
            first_name=identity.first_name,
            role=UserRole.ADMIN if is_admin else UserRole.STUDENT,
            microsoft_oid=identity.oid,
        )
        .on_conflict_do_nothing()
    )
    user = session.scalar(
        select(User).where(User.microsoft_oid == identity.oid).with_for_update()
    )
    if user is None:
        user = session.scalar(
            select(User).where(User.email == identity.email).with_for_update()
        )
    if (
        user is None
        or not user.is_active
        or user.microsoft_oid not in (None, identity.oid)
    ):
        raise academic_account_required()

    user.microsoft_oid = identity.oid
    user.name = identity.name
    user.first_name = identity.first_name
    if is_admin:
        user.role = UserRole.ADMIN
    user.last_login_at = datetime.now(UTC)
    return user
