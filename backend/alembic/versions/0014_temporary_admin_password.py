"""Add first-login password change flag for bootstrap administrators.

Revision ID: 0014_temporary_admin_password
Revises: 0013_dynamic_rbac
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0014_temporary_admin_password"
down_revision: str | None = "0013_dynamic_rbac"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column(
            "must_change_password",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_column("users", "must_change_password")
