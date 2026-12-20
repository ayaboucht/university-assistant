"""Identifie et protège le premier administrateur académique."""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Attribue le statut au premier administrateur réel et actif."""
    op.add_column(
        "users",
        sa.Column(
            "is_super_admin", sa.Boolean(), nullable=False, server_default=sa.false()
        ),
    )
    op.execute(
        """
        UPDATE users SET is_super_admin = true
        WHERE id = (
            SELECT id FROM users
            WHERE role = 'admin' AND is_active AND NOT must_change_password
                AND (password_hash IS NOT NULL OR microsoft_oid IS NOT NULL)
            ORDER BY created_at, id
            LIMIT 1
        )
        """
    )
    op.create_check_constraint(
        "ck_users_super_admin_active",
        "users",
        "NOT is_super_admin OR (role = 'admin' AND is_active)",
    )
    op.create_index(
        "uq_users_super_admin",
        "users",
        ["is_super_admin"],
        unique=True,
        postgresql_where=sa.text("is_super_admin"),
    )


def downgrade() -> None:
    """Retire le statut supplémentaire."""
    op.drop_index("uq_users_super_admin", table_name="users")
    op.drop_constraint("ck_users_super_admin_active", "users", type_="check")
    op.drop_column("users", "is_super_admin")
