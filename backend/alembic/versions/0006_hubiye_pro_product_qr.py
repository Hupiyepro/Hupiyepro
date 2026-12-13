"""Add HUBIYE PRO product serials and product-level QR credentials.

Revision ID: 0006_hubiye_pro
Revises: 0005_stage_5
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006_hubiye_pro"
down_revision: str | None = "0005_stage_5"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE SEQUENCE product_code_seq START WITH 1")
    op.execute("CREATE SEQUENCE product_serial_seq START WITH 1")
    op.add_column("products", sa.Column("serial_number", sa.String(length=64), nullable=True))
    op.execute(
        "UPDATE products SET serial_number = 'HP-' || nextval('product_serial_seq')::TEXT "
        "WHERE serial_number IS NULL"
    )
    op.alter_column("products", "serial_number", nullable=False)
    op.create_unique_constraint(
        "uq_products_serial_number", "products", ["serial_number"]
    )
    op.execute(
        """
        SELECT setval(
            'product_code_seq',
            GREATEST(
                COALESCE(MAX(substring(product_code FROM '^HP-PRD-([0-9]+)$')::BIGINT), 1),
                1
            ),
            COALESCE(BOOL_OR(substring(product_code FROM '^HP-PRD-([0-9]+)$') IS NOT NULL), false)
        )
        FROM products
        """
    )
    op.create_table(
        "product_qr_codes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("image_path", sa.String(length=512), nullable=False),
        sa.Column(
            "qr_active", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("qr_activated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("qr_revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("qr_revoked_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("qr_revocation_reason", sa.String(length=500), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "qr_revoked_at IS NULL OR qr_active = false",
            name="ck_product_qr_codes_revoked_inactive",
        ),
        sa.ForeignKeyConstraint(
            ["product_id"], ["products.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["qr_revoked_by_user_id"], ["users.id"], ondelete="SET NULL"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("product_id", name="uq_product_qr_codes_product_id"),
        sa.UniqueConstraint("token_hash", name="uq_product_qr_codes_token_hash"),
    )
    op.add_column(
        "product_scans",
        sa.Column(
            "scan_type",
            sa.String(length=24),
            server_default="CUSTOMER_QR_SCAN",
            nullable=False,
        ),
    )
    op.create_check_constraint(
        "ck_product_scans_scan_type",
        "product_scans",
        "scan_type IN ('CUSTOMER_QR_SCAN', 'ADMIN_VERIFICATION', 'SYSTEM_REGISTRATION')",
    )
    op.create_index(
        "ix_product_scans_type_scanned",
        "product_scans",
        ["scan_type", "scanned_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_product_scans_type_scanned", table_name="product_scans")
    op.drop_constraint("ck_product_scans_scan_type", "product_scans", type_="check")
    op.drop_column("product_scans", "scan_type")
    op.drop_table("product_qr_codes")
    op.drop_constraint("uq_products_serial_number", "products", type_="unique")
    op.drop_column("products", "serial_number")
    op.execute("DROP SEQUENCE product_serial_seq")
    op.execute("DROP SEQUENCE product_code_seq")
