"""Expand registration batch approval statuses.

Revision ID: 0011_batch_approval_statuses
Revises: 0010_batch_master_samples
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0011_batch_approval_statuses"
down_revision: str | None = "0010_batch_master_samples"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


OLD_STATUSES = "('DRAFT', 'PENDING_REVIEW', 'APPROVED', 'SUSPENDED', 'CLOSED')"
NEW_STATUSES = (
    "('DRAFT', 'PENDING_REVIEW', 'APPROVED', 'PARTIALLY_APPROVED', "
    "'REJECTED', 'SUSPENDED', 'RECALLED', 'CLOSED')"
)


def upgrade() -> None:
    op.drop_constraint(
        "ck_registration_batches_status",
        "registration_batches",
        type_="check",
    )
    op.create_check_constraint(
        "ck_registration_batches_status",
        "registration_batches",
        f"status IN {NEW_STATUSES}",
    )


def downgrade() -> None:
    op.execute(
        "UPDATE registration_batches SET status = 'PENDING_REVIEW' "
        "WHERE status IN ('PARTIALLY_APPROVED', 'REJECTED', 'RECALLED')"
    )
    op.drop_constraint(
        "ck_registration_batches_status",
        "registration_batches",
        type_="check",
    )
    op.create_check_constraint(
        "ck_registration_batches_status",
        "registration_batches",
        f"status IN {OLD_STATUSES}",
    )
