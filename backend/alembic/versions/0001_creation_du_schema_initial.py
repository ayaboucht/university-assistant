"""Création du schéma initial."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

USERS = "users"
CONVERSATIONS = "conversations"
DOCUMENTS = "documents"
CHUNKS = "chunks"
MESSAGES = "messages"
CREATED_AT = "created_at"


def _id_column() -> sa.Column:
    """Déclare la clé UUID générée par PostgreSQL."""
    return sa.Column(
        "id", sa.Uuid(), server_default=sa.func.gen_random_uuid(), primary_key=True
    )


def _create_users() -> None:
    """Crée les comptes et leur contrainte de rôle."""
    op.create_table(
        USERS,
        _id_column(),
        sa.Column("email", sa.Text(), nullable=False, unique=True),
        sa.Column("name", sa.Text()),
        sa.Column("first_name", sa.Text()),
        sa.Column(
            "role",
            sa.Enum(
                "student",
                "admin",
                name="user_role",
                native_enum=False,
                create_constraint=True,
            ),
            server_default="student",
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("microsoft_oid", sa.Text()),
        sa.Column(
            CREATED_AT,
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("last_login_at", sa.DateTime(timezone=True)),
    )


def _create_conversations() -> None:
    """Crée les conversations et l’index de leur historique."""
    op.create_table(
        CONVERSATIONS,
        _id_column(),
        sa.Column("user_id", sa.Uuid(), sa.ForeignKey(f"{USERS}.id"), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column(
            CREATED_AT,
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_conversations_user_updated", CONVERSATIONS, ["user_id", "updated_at"]
    )


def _create_documents() -> None:
    """Crée les documents et la contrainte de dédoublonnage."""
    op.create_table(
        DOCUMENTS,
        _id_column(),
        sa.Column("filename", sa.Text(), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False, unique=True),
        sa.Column("category", sa.Text()),
        sa.Column("academic_year", sa.Text()),
        sa.Column("program", sa.Text()),
        sa.Column("semester", sa.Text()),
        sa.Column("valid_until", sa.Date()),
        sa.Column("version", sa.Text()),
        sa.Column(
            "status",
            sa.Enum(
                "uploaded",
                "processing",
                "indexed",
                "failed",
                name="document_status",
                native_enum=False,
                create_constraint=True,
            ),
            server_default="uploaded",
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column("error_message", sa.Text()),
        sa.Column(
            "uploaded_by", sa.Uuid(), sa.ForeignKey(f"{USERS}.id"), nullable=False
        ),
        sa.Column(
            "uploaded_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )


def _create_chunks() -> None:
    """Crée les passages et l’index de leur position dans le document."""
    op.create_table(
        CHUNKS,
        _id_column(),
        sa.Column(
            "document_id",
            sa.Uuid(),
            sa.ForeignKey(f"{DOCUMENTS}.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("page", sa.Integer()),
        sa.Column("chunk_index", sa.Integer(), nullable=False),
        sa.Column("text", sa.Text(), nullable=False),
    )
    op.create_index("ix_chunks_document_index", CHUNKS, ["document_id", "chunk_index"])


def _create_messages() -> None:
    """Crée les messages, leurs sources JSONB et leur index chronologique."""
    op.create_table(
        MESSAGES,
        _id_column(),
        sa.Column(
            "conversation_id",
            sa.Uuid(),
            sa.ForeignKey(f"{CONVERSATIONS}.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "role",
            sa.Enum(
                "user",
                "assistant",
                name="message_role",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column(
            "sources",
            postgresql.JSONB(),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "is_grounded", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
        sa.Column("abstained", sa.Boolean(), server_default=sa.false(), nullable=False),
        sa.Column(
            CREATED_AT,
            sa.DateTime(timezone=True),
            server_default=sa.func.clock_timestamp(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_messages_conversation_created", MESSAGES, ["conversation_id", CREATED_AT]
    )


def upgrade() -> None:
    """Crée les cinq tables de l’application."""
    _create_users()
    _create_conversations()
    _create_documents()
    _create_chunks()
    _create_messages()


def downgrade() -> None:
    """Supprime les tables en commençant par celles qui en dépendent."""
    op.drop_table(MESSAGES)
    op.drop_table(CHUNKS)
    op.drop_table(DOCUMENTS)
    op.drop_table(CONVERSATIONS)
    op.drop_table(USERS)
