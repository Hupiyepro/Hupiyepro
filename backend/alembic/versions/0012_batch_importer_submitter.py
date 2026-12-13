"""Add batch importer and submitter snapshots.

Revision ID: 0012_batch_importer_submitter
Revises: 0011_batch_approval_statuses
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0012_batch_importer_submitter"
down_revision: str | None = "0011_batch_approval_statuses"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.alter_column(
        "registration_batches",
        "status",
        existing_type=sa.String(length=20),
        server_default="DRAFT",
    )
    op.add_column(
        "registration_batches",
        sa.Column("importer_name", sa.String(length=180), nullable=True),
    )
    op.add_column(
        "registration_batches",
        sa.Column("submitted_by_user_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "registration_batches",
        sa.Column("submitted_by_name", sa.String(length=180), nullable=True),
    )
    op.create_foreign_key(
        "fk_registration_batches_submitted_by_user_id",
        "registration_batches",
        "users",
        ["submitted_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_registration_batches_importer_name",
        "registration_batches",
        ["importer_name"],
    )
    op.create_index(
        "ix_registration_batches_submitted_by_user_id",
        "registration_batches",
        ["submitted_by_user_id"],
    )
    op.execute(
        """
        UPDATE registration_batches AS rb
        SET importer_name = imported.name
        FROM (
            SELECT p.registration_batch_id, min(i.name) AS name
            FROM products AS p
            JOIN importers AS i ON i.id = p.importer_id
            WHERE p.registration_batch_id IS NOT NULL
            GROUP BY p.registration_batch_id
            HAVING count(DISTINCT p.importer_id) = 1
        ) AS imported
        WHERE rb.id = imported.registration_batch_id
        """
    )
    op.execute(
        """
        UPDATE registration_batches AS rb
        SET submitted_by_user_id = rb.created_by_user_id,
            submitted_by_name = coalesce(customer_profiles.display_name, users.username)
        FROM users
        LEFT JOIN customer_profiles ON customer_profiles.user_id = users.id
        WHERE users.id = rb.created_by_user_id
        """
    )
    op.alter_column("registration_batches", "submitted_by_name", nullable=False)
    op.execute(
        """
        WITH product_statuses AS (
            SELECT
                registration_batch_id,
                count(*) AS total,
                count(*) FILTER (WHERE publication_status = 'APPROVED') AS approved,
                count(*) FILTER (WHERE publication_status = 'REJECTED') AS rejected,
                count(*) FILTER (WHERE publication_status = 'SUSPENDED') AS suspended,
                count(*) FILTER (WHERE publication_status = 'RECALLED') AS recalled,
                count(*) FILTER (WHERE publication_status = 'DRAFT') AS drafts
            FROM products
            WHERE registration_batch_id IS NOT NULL
            GROUP BY registration_batch_id
        )
        UPDATE registration_batches AS rb
        SET status = CASE
            WHEN rb.status = 'CLOSED' THEN 'CLOSED'
            WHEN ps.recalled > 0 THEN 'RECALLED'
            WHEN ps.suspended > 0 THEN 'SUSPENDED'
            WHEN ps.drafts > 0 THEN 'DRAFT'
            WHEN ps.approved = ps.total THEN 'APPROVED'
            WHEN ps.rejected = ps.total THEN 'REJECTED'
            WHEN ps.approved > 0 THEN 'PARTIALLY_APPROVED'
            ELSE 'PENDING_REVIEW'
        END
        FROM product_statuses AS ps
        WHERE rb.id = ps.registration_batch_id
        """
    )
    op.execute(
        """
        UPDATE registration_batches
        SET status = 'DRAFT'
        WHERE status <> 'CLOSED'
          AND NOT EXISTS (
              SELECT 1 FROM products
              WHERE products.registration_batch_id = registration_batches.id
          )
          AND EXISTS (
              SELECT 1 FROM registration_batch_samples
              WHERE registration_batch_samples.registration_batch_id = registration_batches.id
          )
        """
    )


def downgrade() -> None:
    op.alter_column(
        "registration_batches",
        "status",
        existing_type=sa.String(length=20),
        server_default="PENDING_REVIEW",
    )
    op.drop_index(
        "ix_registration_batches_submitted_by_user_id",
        table_name="registration_batches",
    )
    op.drop_index(
        "ix_registration_batches_importer_name",
        table_name="registration_batches",
    )
    op.drop_constraint(
        "fk_registration_batches_submitted_by_user_id",
        "registration_batches",
        type_="foreignkey",
    )
    op.drop_column("registration_batches", "submitted_by_name")
    op.drop_column("registration_batches", "submitted_by_user_id")
    op.drop_column("registration_batches", "importer_name")
