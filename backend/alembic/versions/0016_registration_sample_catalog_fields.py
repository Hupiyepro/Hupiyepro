"""Add importer and structured quality to batch master samples.

Revision ID: 0016_registration_sample_catalog_fields
Revises: 0015_product_quality_and_packaging
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0016_registration_sample_catalog_fields"
down_revision: str | None = "0015_product_quality_and_packaging"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("registration_batch_samples") as batch_op:
        batch_op.add_column(sa.Column("product_quality", sa.String(length=16), nullable=True))
        batch_op.add_column(sa.Column("importer_id", sa.Uuid(), nullable=True))
        batch_op.create_check_constraint(
            "ck_registration_batch_samples_product_quality",
            "product_quality IS NULL OR product_quality IN "
            "('premium', 'high', 'standard', 'low', 'poor')",
        )
        batch_op.create_foreign_key(
            "fk_registration_batch_samples_importer_id",
            "importers",
            ["importer_id"],
            ["id"],
            ondelete="RESTRICT",
        )
        batch_op.create_index("ix_registration_batch_samples_importer_id", ["importer_id"])


def downgrade() -> None:
    populated_values = op.get_bind().execute(
        sa.text(
            "SELECT COUNT(*) FROM registration_batch_samples "
            "WHERE product_quality IS NOT NULL OR importer_id IS NOT NULL"
        )
    ).scalar_one()
    if populated_values:
        raise RuntimeError(
            "Refusing to discard populated master-sample quality or importer references"
        )
    with op.batch_alter_table("registration_batch_samples") as batch_op:
        batch_op.drop_index("ix_registration_batch_samples_importer_id")
        batch_op.drop_constraint(
            "fk_registration_batch_samples_importer_id",
            type_="foreignkey",
        )
        batch_op.drop_constraint(
            "ck_registration_batch_samples_product_quality",
            type_="check",
        )
        batch_op.drop_column("importer_id")
        batch_op.drop_column("product_quality")
