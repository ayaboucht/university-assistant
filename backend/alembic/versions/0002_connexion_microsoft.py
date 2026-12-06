"""Ajoute les échanges temporaires de connexion Microsoft."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

MICROSOFT_FLOWS = "microsoft_flows"
MICROSOFT_CODES = "microsoft_codes"
USER_OID_UNIQUE = "users_microsoft_oid_key"


def upgrade() -> None:
    """Prépare l’état de connexion et les codes à usage unique."""
    op.create_unique_constraint(USER_OID_UNIQUE, "users", ["microsoft_oid"])
    op.create_table(
        MICROSOFT_FLOWS,
        sa.Column("state_hash", sa.String(64), primary_key=True),
        sa.Column("challenge", sa.String(64), nullable=False),
        sa.Column("flow", JSONB, nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        MICROSOFT_CODES,
        sa.Column("code_hash", sa.String(64), primary_key=True),
        sa.Column("challenge", sa.String(64), nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    """Retire les échanges et la contrainte d’identité Microsoft."""
    op.drop_table(MICROSOFT_CODES)
    op.drop_table(MICROSOFT_FLOWS)
    op.drop_constraint(USER_OID_UNIQUE, "users", type_="unique")
