"""Stage 4 QR verification, scan history, and credential revocation.

Revision ID: 0004_stage_4
Revises: 0003_stage_3
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0004_stage_4"
down_revision: str | None = "0003_stage_3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


SCAN_RESULTS = (
    "'VERIFIED', 'NOT_APPROVED', 'EXPIRED', 'RECALLED', 'SUSPENDED', "
    "'INVALID_QR', 'SUSPICIOUS_QR', 'UNDER_INVESTIGATION', "
    "'SUSPICIOUS', 'UNKNOWN'"
)


def upgrade() -> None:
    op.add_column(
        "product_serials",
        sa.Column("qr_revoked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "product_serials",
        sa.Column("qr_revoked_by_user_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "product_serials",
        sa.Column("qr_revocation_reason", sa.String(length=500), nullable=True),
    )
    op.create_foreign_key(
        "fk_product_serials_qr_revoked_by_user_id_users",
        "product_serials",
        "users",
        ["qr_revoked_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )

    op.add_column("product_scans", sa.Column("product_id", sa.Uuid(), nullable=True))
    op.add_column("product_scans", sa.Column("batch_id", sa.Uuid(), nullable=True))
    op.add_column("product_scans", sa.Column("token_hash", sa.String(length=64), nullable=True))
    op.add_column("product_scans", sa.Column("idempotency_key", sa.Uuid(), nullable=True))
    op.add_column("product_scans", sa.Column("verification_payload", sa.JSON(), nullable=True))
    op.create_foreign_key(
        "fk_product_scans_product_id_products",
        "product_scans",
        "products",
        ["product_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_product_scans_batch_id_product_batches",
        "product_scans",
        "product_batches",
        ["batch_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.alter_column(
        "product_scans",
        "result",
        existing_type=sa.String(length=16),
        type_=sa.String(length=32),
        existing_nullable=False,
    )
    op.drop_constraint("ck_product_scans_result", "product_scans", type_="check")
    op.create_check_constraint(
        "ck_product_scans_result",
        "product_scans",
        f"result IN ({SCAN_RESULTS})",
    )
    op.create_index("ix_product_scans_token_hash", "product_scans", ["token_hash"])
    op.create_index(
        "uq_product_scans_idempotency_key",
        "product_scans",
        ["idempotency_key"],
        unique=True,
    )
    op.create_index(
        "ix_product_scans_product_scanned",
        "product_scans",
        ["product_id", "scanned_at"],
    )
    op.create_index(
        "ix_product_scans_batch_scanned",
        "product_scans",
        ["batch_id", "scanned_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_product_scans_batch_scanned", table_name="product_scans")
    op.drop_index("ix_product_scans_product_scanned", table_name="product_scans")
    op.drop_index("uq_product_scans_idempotency_key", table_name="product_scans")
    op.drop_index("ix_product_scans_token_hash", table_name="product_scans")
    op.drop_constraint("ck_product_scans_result", "product_scans", type_="check")
    op.create_check_constraint(
        "ck_product_scans_result",
        "product_scans",
        "result IN ('VERIFIED', 'SUSPICIOUS', 'UNKNOWN', 'EXPIRED', 'RECALLED')",
    )
    op.alter_column(
        "product_scans",
        "result",
        existing_type=sa.String(length=32),
        type_=sa.String(length=16),
        existing_nullable=False,
    )
    op.drop_constraint("fk_product_scans_batch_id_product_batches", "product_scans", type_="foreignkey")
    op.drop_constraint("fk_product_scans_product_id_products", "product_scans", type_="foreignkey")
    op.drop_column("product_scans", "verification_payload")
    op.drop_column("product_scans", "idempotency_key")
    op.drop_column("product_scans", "token_hash")
    op.drop_column("product_scans", "batch_id")
    op.drop_column("product_scans", "product_id")
    op.drop_constraint(
        "fk_product_serials_qr_revoked_by_user_id_users",
        "product_serials",
        type_="foreignkey",
    )
    op.drop_column("product_serials", "qr_revocation_reason")
    op.drop_column("product_serials", "qr_revoked_by_user_id")
    op.drop_column("product_serials", "qr_revoked_at")
