"""Ajoute les demandes d’accès et les mots de passe provisoires."""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Conserve les comptes existants et leur historique d’invitation."""
    op.add_column(
        "users",
        sa.Column(
            "must_change_password",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.add_column(
        "users",
        sa.Column(
            "created_by_invitation",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.execute(
        """UPDATE users SET created_by_invitation = true
        WHERE EXISTS (
            SELECT 1 FROM registration_invitations
            WHERE registration_invitations.email = users.email
            AND registration_invitations.used_at IS NOT NULL
        )"""
    )
    op.create_table(
        "account_access_requests",
        sa.Column("email", sa.Text(), primary_key=True),
        sa.Column("requested_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    """Retire les nouveaux champs et la table des demandes."""
    op.drop_table("account_access_requests")
    op.drop_column("users", "created_by_invitation")
    op.drop_column("users", "must_change_password")
