"""Ajoute l’inscription sur invitation et l’initialisation de l’admin."""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

INVITATIONS = "registration_invitations"
SETUP = "registration_setup"


def upgrade() -> None:
    """Crée les tables d’inscription."""
    op.create_table(
        INVITATIONS,
        sa.Column("email", sa.Text(), primary_key=True),
        sa.Column("code_hash", sa.String(64), nullable=False),
        sa.Column(
            "role",
            sa.Enum(
                "student",
                "admin",
                name="registration_role",
                native_enum=False,
                create_constraint=True,
            ),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        SETUP,
        sa.Column("name", sa.String(32), primary_key=True),
        sa.Column("claimed_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    """Retire les tables d’inscription."""
    op.drop_table(SETUP)
    op.drop_table(INVITATIONS)
