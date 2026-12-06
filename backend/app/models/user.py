"""Comptes et rôles des utilisateurs."""

from datetime import datetime
from enum import StrEnum

from sqlalchemy import DateTime, Text, func, text, true
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, enum_column


class UserRole(StrEnum):
    """Rôles accessibles dans l’application."""

    STUDENT = "student"
    ADMIN = "admin"


class User(Base):
    """Compte pouvant se connecter et posséder des conversations."""

    __tablename__ = "users"

    email: Mapped[str] = mapped_column(Text, unique=True)
    name: Mapped[str | None] = mapped_column(Text)
    first_name: Mapped[str | None] = mapped_column(Text)
    role: Mapped[UserRole] = mapped_column(
        enum_column(UserRole, "user_role"), server_default=UserRole.STUDENT.value
    )
    is_active: Mapped[bool] = mapped_column(server_default=true())
    microsoft_oid: Mapped[str | None] = mapped_column(Text, unique=True)
    password_hash: Mapped[str | None] = mapped_column(Text)
    failed_password_attempts: Mapped[int] = mapped_column(server_default=text("0"))
    password_locked_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
