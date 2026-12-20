"""Liens temporaires de récupération des mots de passe."""

from sqlalchemy import Column, DateTime, ForeignKey, String, Table, Uuid

from .base import Base

password_reset_requests = Table(
    "password_reset_requests",
    Base.metadata,
    Column(
        "user_id", Uuid(), ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    ),
    Column("token_hash", String(64), nullable=False, unique=True),
    Column("sent_at", DateTime(timezone=True), nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
)
