"""Add administrative product registration batches.

Revision ID: 0009_registration_batches
Revises: 0008_customer_email_verification
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0009_registration_batches"
down_revision: str | None = "0008_customer_email_verification"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "registration_batches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("batch_number", sa.String(length=100), nullable=False),
        sa.Column("name", sa.String(length=180), nullable=True),
        sa.Column("category_id", sa.Uuid(), nullable=False),
        sa.Column("manufacturer_id", sa.Uuid(), nullable=False),
        sa.Column("registration_date", sa.Date(), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default="PENDING_REVIEW",
            nullable=False,
        ),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=False),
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
            "status IN ('DRAFT', 'PENDING_REVIEW', 'APPROVED', 'SUSPENDED', 'CLOSED')",
            name="ck_registration_batches_status",
        ),
        sa.ForeignKeyConstraint(
            ["category_id"], ["product_categories.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["manufacturer_id"], ["manufacturers.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"], ["users.id"], ondelete="RESTRICT"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("batch_number"),
    )
    op.create_index(
        "ix_registration_batches_registered",
        "registration_batches",
        ["registration_date"],
    )
    op.create_index(
        "ix_registration_batches_status",
        "registration_batches",
        ["status"],
    )
    op.create_index(
        "ix_registration_batches_category_id",
        "registration_batches",
        ["category_id"],
    )
    op.create_index(
        "ix_registration_batches_manufacturer_id",
        "registration_batches",
        ["manufacturer_id"],
    )
    op.create_index(
        "ix_registration_batches_created_by_user_id",
        "registration_batches",
        ["created_by_user_id"],
    )
    op.add_column(
        "products",
        sa.Column("registration_batch_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "products",
        sa.Column("quality_information", sa.Text(), nullable=True),
    )
    op.add_column(
        "products",
        sa.Column("allowed_restrictions", sa.Text(), nullable=True),
    )
    op.add_column(
        "products",
        sa.Column("product_references", sa.Text(), nullable=True),
    )
    op.create_foreign_key(
        "fk_products_registration_batch_id",
        "products",
        "registration_batches",
        ["registration_batch_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_index(
        "ix_products_registration_batch_id",
        "products",
        ["registration_batch_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_products_registration_batch_id", table_name="products")
    op.drop_constraint(
        "fk_products_registration_batch_id", "products", type_="foreignkey"
    )
    op.drop_column("products", "product_references")
    op.drop_column("products", "allowed_restrictions")
    op.drop_column("products", "quality_information")
    op.drop_column("products", "registration_batch_id")
    op.drop_index(
        "ix_registration_batches_created_by_user_id",
        table_name="registration_batches",
    )
    op.drop_index(
        "ix_registration_batches_manufacturer_id",
        table_name="registration_batches",
    )
    op.drop_index(
        "ix_registration_batches_category_id",
        table_name="registration_batches",
    )
    op.drop_index(
        "ix_registration_batches_status",
        table_name="registration_batches",
    )
    op.drop_index(
        "ix_registration_batches_registered",
        table_name="registration_batches",
    )
    op.drop_table("registration_batches")
