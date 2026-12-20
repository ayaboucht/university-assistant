"""Comptes et rôles des utilisateurs."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import CheckConstraint, DateTime, Index, Text, false, func, text, true
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, enum_column


class UserRole(StrEnum):
    """Rôles accessibles dans l’application."""

    STUDENT = "student"
    ADMIN = "admin"


class User(Base):
    """Compte pouvant se connecter et posséder des conversations."""

    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(
            "NOT is_super_admin OR (role = 'admin' AND is_active)",
            name="ck_users_super_admin_active",
        ),
        Index(
            "uq_users_super_admin",
            "is_super_admin",
            unique=True,
            postgresql_where=text("is_super_admin"),
            sqlite_where=text("is_super_admin"),
        ),
    )

    email: Mapped[str] = mapped_column(Text, unique=True)
    name: Mapped[str | None] = mapped_column(Text)
    first_name: Mapped[str | None] = mapped_column(Text)
    role: Mapped[UserRole] = mapped_column(
        enum_column(UserRole, "user_role"), server_default=UserRole.STUDENT.value
    )
    is_active: Mapped[bool] = mapped_column(server_default=true())
    is_super_admin: Mapped[bool] = mapped_column(server_default=false())
    microsoft_oid: Mapped[str | None] = mapped_column(Text, unique=True)
    password_hash: Mapped[str | None] = mapped_column(Text)
    session_version: Mapped[int] = mapped_column(server_default=text("0"))
    must_change_password: Mapped[bool] = mapped_column(server_default=false())
    created_by_invitation: Mapped[bool] = mapped_column(server_default=false())
    failed_password_attempts: Mapped[int] = mapped_column(server_default=text("0"))
    password_locked_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    @property
    def can_resend_credentials(self) -> bool:
        """Indique si les identifiants provisoires peuvent être renouvelés."""
        return (
            self.is_active
            and self.created_by_invitation
            and self.must_change_password
            and self.last_login_at is None
        )
