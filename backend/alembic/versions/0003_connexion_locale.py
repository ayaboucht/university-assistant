"""Ajoute le mot de passe et le compteur de tentatives des comptes locaux."""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

USERS = "users"


def upgrade() -> None:
    """Prépare la connexion locale pour les comptes nouveaux et existants."""
    op.add_column(USERS, sa.Column("password_hash", sa.Text()))
    op.add_column(
        USERS,
        sa.Column(
            "failed_password_attempts",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
    )
    op.add_column(USERS, sa.Column("password_locked_until", sa.DateTime(timezone=True)))


def downgrade() -> None:
    """Retire les informations de connexion locale."""
    op.drop_column(USERS, "password_locked_until")
    op.drop_column(USERS, "failed_password_attempts")
    op.drop_column(USERS, "password_hash")
