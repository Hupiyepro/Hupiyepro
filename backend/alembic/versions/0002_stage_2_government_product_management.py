"""Stage 2 government product management and QR credentials.

Revision ID: 0002_stage_2
Revises: 0001_stage_1
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0002_stage_2"
down_revision: str | None = "0001_stage_1"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "product_categories",
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.add_column(
        "manufacturers",
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.create_table(
        "importers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=180), nullable=False),
        sa.Column("country", sa.String(length=120), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.add_column("products", sa.Column("product_code", sa.String(length=64), nullable=True))
    op.add_column("products", sa.Column("brand", sa.String(length=120), nullable=True))
    op.add_column("products", sa.Column("importer_id", sa.Uuid(), nullable=True))
    op.add_column("products", sa.Column("country_of_origin", sa.String(length=120), nullable=True))
    op.add_column("products", sa.Column("image_path", sa.String(length=512), nullable=True))
    op.add_column(
        "products",
        sa.Column("is_active", sa.Boolean(), server_default=sa.true(), nullable=False),
    )
    op.execute(
        "UPDATE products "
        "SET product_code = 'LEGACY-' || replace(id::text, '-', '') "
        "WHERE product_code IS NULL"
    )
    op.alter_column("products", "product_code", nullable=False)
    op.create_unique_constraint("uq_products_product_code", "products", ["product_code"])
    op.create_index("ix_products_importer_id", "products", ["importer_id"], unique=False)
    op.create_foreign_key(
        None,
        "products",
        "importers",
        ["importer_id"],
        ["id"],
        ondelete="RESTRICT",
    )

    op.drop_constraint("ck_products_publication_status", "products", type_="check")
    op.execute(
        "UPDATE products SET publication_status = 'APPROVED' "
        "WHERE publication_status = 'PUBLISHED'"
    )
    op.create_check_constraint(
        "ck_products_publication_status",
        "products",
        "publication_status IN "
        "('DRAFT', 'PENDING_REVIEW', 'APPROVED', 'REJECTED', 'SUSPENDED', 'RECALLED')",
    )

    op.add_column(
        "product_batches",
        sa.Column(
            "quality_status",
            sa.String(length=16),
            server_default="PENDING",
            nullable=False,
        ),
    )
    op.add_column(
        "product_batches",
        sa.Column(
            "inspection_status",
            sa.String(length=16),
            server_default="NOT_INSPECTED",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_product_batches_quality_status",
        "product_batches",
        "quality_status IN ('PENDING', 'PASSED', 'FAILED')",
    )
    op.create_check_constraint(
        "ck_product_batches_inspection_status",
        "product_batches",
        "inspection_status IN ('NOT_INSPECTED', 'PENDING', 'PASSED', 'FAILED')",
    )

    op.add_column("product_serials", sa.Column("qr_token_hash", sa.String(length=64), nullable=True))
    op.add_column("product_serials", sa.Column("qr_image_path", sa.String(length=512), nullable=True))
    op.add_column(
        "product_serials",
        sa.Column("qr_active", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column(
        "product_serials",
        sa.Column("qr_activated_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_unique_constraint(
        "uq_product_serials_qr_token_hash",
        "product_serials",
        ["qr_token_hash"],
    )
    op.create_table(
        "product_approval_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(length=16), nullable=False),
        sa.Column("previous_status", sa.String(length=16), nullable=False),
        sa.Column("new_status", sa.String(length=16), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "action IN ('CREATE', 'EDIT', 'SUBMIT', 'APPROVE', 'REJECT', 'SUSPEND', 'RECALL', 'PUBLISH')",
            name="ck_product_approval_history_action",
        ),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_product_approval_history_product_created",
        "product_approval_history",
        ["product_id", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_product_approval_history_product_created", table_name="product_approval_history"
    )
    op.drop_table("product_approval_history")
    op.drop_constraint(
        "uq_product_serials_qr_token_hash", "product_serials", type_="unique"
    )
    op.drop_column("product_serials", "qr_activated_at")
    op.drop_column("product_serials", "qr_active")
    op.drop_column("product_serials", "qr_image_path")
    op.drop_column("product_serials", "qr_token_hash")
    op.drop_constraint(
        "ck_product_batches_inspection_status", "product_batches", type_="check"
    )
    op.drop_constraint("ck_product_batches_quality_status", "product_batches", type_="check")
    op.drop_column("product_batches", "inspection_status")
    op.drop_column("product_batches", "quality_status")

    op.drop_constraint("ck_products_publication_status", "products", type_="check")
    op.execute(
        "UPDATE products SET publication_status = CASE "
        "WHEN publication_status = 'APPROVED' THEN 'PUBLISHED' "
        "WHEN publication_status = 'RECALLED' THEN 'RECALLED' "
        "ELSE 'DRAFT' END"
    )
    op.create_check_constraint(
        "ck_products_publication_status",
        "products",
        "publication_status IN ('DRAFT', 'PUBLISHED', 'RECALLED')",
    )
    op.drop_constraint("products_importer_id_fkey", "products", type_="foreignkey")
    op.drop_index("ix_products_importer_id", table_name="products")
    op.drop_constraint("uq_products_product_code", "products", type_="unique")
    op.drop_column("products", "is_active")
    op.drop_column("products", "image_path")
    op.drop_column("products", "country_of_origin")
    op.drop_column("products", "importer_id")
    op.drop_column("products", "brand")
    op.drop_column("products", "product_code")
    op.drop_table("importers")
    op.drop_column("manufacturers", "is_active")
    op.drop_column("product_categories", "is_active")
