"""Stage 3 customer access, phone verification, and public product locations.

Revision ID: 0003_stage_3
Revises: 0002_stage_2
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003_stage_3"
down_revision: str | None = "0002_stage_2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("customer_profiles", sa.Column("email", sa.String(length=254), nullable=True))
    op.add_column(
        "customer_profiles",
        sa.Column("phone_verified_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "uq_customer_profiles_email",
        "customer_profiles",
        ["email"],
        unique=True,
    )
    op.create_table(
        "product_cities",
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("city_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["city_id"], ["cities.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("product_id", "city_id"),
    )
    op.create_index("ix_product_cities_city_id", "product_cities", ["city_id"])
    op.create_table(
        "phone_otp_challenges",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("phone_number", sa.String(length=24), nullable=False),
        sa.Column("purpose", sa.String(length=32), nullable=False),
        sa.Column("otp_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "purpose IN ('CUSTOMER_REGISTRATION')",
            name="ck_phone_otp_challenges_purpose",
        ),
        sa.CheckConstraint(
            "attempt_count >= 0",
            name="ck_phone_otp_challenges_attempt_count",
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_phone_otp_active_phone_purpose",
        "phone_otp_challenges",
        ["phone_number", "purpose"],
        unique=True,
        postgresql_where=sa.text("consumed_at IS NULL"),
        sqlite_where=sa.text("consumed_at IS NULL"),
    )
    op.create_index(
        "ix_phone_otp_phone_created",
        "phone_otp_challenges",
        ["phone_number", "created_at"],
    )
    op.create_index(
        "ix_phone_otp_ip_created",
        "phone_otp_challenges",
        ["ip_address", "created_at"],
    )
    op.create_table(
        "customer_saved_products",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_customer_saved_products_user_created",
        "customer_saved_products",
        ["user_id", "created_at"],
    )
    op.create_index(
        "uq_customer_saved_products_user_product",
        "customer_saved_products",
        ["user_id", "product_id"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("uq_customer_saved_products_user_product", table_name="customer_saved_products")
    op.drop_index("ix_customer_saved_products_user_created", table_name="customer_saved_products")
    op.drop_table("customer_saved_products")
    op.drop_index("ix_phone_otp_ip_created", table_name="phone_otp_challenges")
    op.drop_index("ix_phone_otp_phone_created", table_name="phone_otp_challenges")
    op.drop_index("uq_phone_otp_active_phone_purpose", table_name="phone_otp_challenges")
    op.drop_table("phone_otp_challenges")
    op.drop_index("ix_product_cities_city_id", table_name="product_cities")
    op.drop_table("product_cities")
    op.drop_index("uq_customer_profiles_email", table_name="customer_profiles")
    op.drop_column("customer_profiles", "phone_verified_at")
    op.drop_column("customer_profiles", "email")
