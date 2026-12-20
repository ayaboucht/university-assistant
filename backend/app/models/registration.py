"""Demandes d’accès et anciennes tables d’inscription conservées pour les migrations."""

from sqlalchemy import Column, DateTime, String, Table, Text

from .base import Base, enum_column
from .user import UserRole

account_access_requests = Table(
    "account_access_requests",
    Base.metadata,
    Column("email", Text, primary_key=True),
    Column("requested_at", DateTime(timezone=True), nullable=False),
)

registration_invitations = Table(
    "registration_invitations",
    Base.metadata,
    Column("email", Text, primary_key=True),
    Column("code_hash", String(64), nullable=False),
    Column("role", enum_column(UserRole, "registration_role"), nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
    Column("used_at", DateTime(timezone=True)),
)

registration_setup = Table(
    "registration_setup",
    Base.metadata,
    Column("name", String(32), primary_key=True),
    Column("claimed_at", DateTime(timezone=True), nullable=False),
)

student_registration_codes = Table(
    "student_registration_codes",
    Base.metadata,
    Column("email", Text, primary_key=True),
    Column("code_hash", String(64), nullable=False),
    Column("sent_at", DateTime(timezone=True), nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
)
