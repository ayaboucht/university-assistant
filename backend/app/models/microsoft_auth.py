"""État temporaire de la connexion Microsoft et de son échange local."""

from sqlalchemy import Column, DateTime, ForeignKey, String, Table, Uuid
from sqlalchemy.dialects.postgresql import JSONB

from .base import Base

HASH_LENGTH = 64

microsoft_flows = Table(
    "microsoft_flows",
    Base.metadata,
    Column("state_hash", String(HASH_LENGTH), primary_key=True),
    Column("challenge", String(HASH_LENGTH), nullable=False),
    Column("flow", JSONB, nullable=False),
    Column("expires_at", DateTime(timezone=True), nullable=False),
)

microsoft_codes = Table(
    "microsoft_codes",
    Base.metadata,
    Column("code_hash", String(HASH_LENGTH), primary_key=True),
    Column("challenge", String(HASH_LENGTH), nullable=False),
    Column(
        "user_id", Uuid(), ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    ),
    Column("expires_at", DateTime(timezone=True), nullable=False),
)
