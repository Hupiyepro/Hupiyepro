"""Add batch master samples and generated-product lineage.

Revision ID: 0010_batch_master_samples
Revises: 0009_registration_batches
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0010_batch_master_samples"
down_revision: str | None = "0009_registration_batches"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "uq_registration_batches_batch_number_lower",
        "registration_batches",
        [sa.text("lower(batch_number)")],
        unique=True,
    )
    op.add_column(
        "registration_batches",
        sa.Column("total_quantity", sa.Integer(), server_default="0", nullable=False),
    )
    op.create_check_constraint(
        "ck_registration_batches_nonnegative_quantity",
        "registration_batches",
        "total_quantity >= 0",
    )
    op.execute(
        """
        UPDATE registration_batches
        SET total_quantity = (
            SELECT count(*)
            FROM products
            WHERE products.registration_batch_id = registration_batches.id
        )
        """
    )
    op.create_table(
        "registration_batch_samples",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("registration_batch_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("brand", sa.String(length=120), nullable=False),
        sa.Column("country_of_origin", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("image_path", sa.String(length=512), nullable=False),
        sa.Column("manufacturing_date", sa.Date(), nullable=True),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        sa.Column("quality_information", sa.Text(), nullable=True),
        sa.Column("max_allowed_selling_price", sa.Numeric(12, 2), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("allowed_restrictions", sa.Text(), nullable=True),
        sa.Column("product_references", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "expiry_date IS NULL OR manufacturing_date IS NULL "
            "OR expiry_date >= manufacturing_date",
            name="ck_registration_batch_samples_valid_dates",
        ),
        sa.ForeignKeyConstraint(
            ["registration_batch_id"],
            ["registration_batches.id"],
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("registration_batch_id"),
    )
    op.add_column("products", sa.Column("source_sample_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_products_source_sample_id",
        "products",
        "registration_batch_samples",
        ["source_sample_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_products_source_sample_id", "products", ["source_sample_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_products_source_sample_id", table_name="products")
    op.drop_constraint("fk_products_source_sample_id", "products", type_="foreignkey")
    op.drop_column("products", "source_sample_id")
    op.drop_table("registration_batch_samples")
    op.drop_constraint(
        "ck_registration_batches_nonnegative_quantity",
        "registration_batches",
        type_="check",
    )
    op.drop_column("registration_batches", "total_quantity")
    op.drop_index(
        "uq_registration_batches_batch_number_lower",
        table_name="registration_batches",
    )
