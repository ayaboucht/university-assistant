"""Ajoute les codes de vérification des boîtes académiques."""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None

CODES = "student_registration_codes"


def upgrade() -> None:
    """Stocke l’empreinte d’un code temporaire par adresse."""
    op.create_table(
        CODES,
        sa.Column("email", sa.Text(), primary_key=True),
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    """Retire les codes temporaires."""
    op.drop_table(CODES)
