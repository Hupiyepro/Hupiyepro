"""Stage 5 price control and customer overpricing investigations.

Revision ID: 0005_stage_5
Revises: 0004_stage_4
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005_stage_5"
down_revision: str | None = "0004_stage_4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


REPORT_STATUSES = (
    "'SUBMITTED', 'UNDER_REVIEW', 'INVESTIGATING', 'VERIFIED', "
    "'ACTION_REQUIRED', 'RESOLVED', 'REJECTED'"
)


def upgrade() -> None:
    op.add_column(
        "product_prices",
        sa.Column(
            "price_type",
            sa.String(length=24),
            server_default="MAXIMUM_RETAIL",
            nullable=False,
        ),
    )
    op.add_column(
        "product_prices",
        sa.Column("status", sa.String(length=16), server_default="ACTIVE", nullable=False),
    )
    op.add_column(
        "product_prices",
        sa.Column("updated_by_user_id", sa.Uuid(), nullable=True),
    )
    op.add_column(
        "product_prices",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.create_foreign_key(
        "fk_product_prices_updated_by_user_id_users",
        "product_prices",
        "users",
        ["updated_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_check_constraint(
        "ck_product_prices_type",
        "product_prices",
        "price_type IN ('MAXIMUM_RETAIL', 'WHOLESALE', 'APPROVED_SELLING')",
    )
    op.create_check_constraint(
        "ck_product_prices_status",
        "product_prices",
        "status IN ('ACTIVE', 'INACTIVE')",
    )
    op.create_check_constraint(
        "ck_product_prices_effective_range",
        "product_prices",
        "effective_until IS NULL OR effective_until > effective_from",
    )
    op.drop_index("ix_product_prices_product_effective", table_name="product_prices")
    op.create_index(
        "ix_product_prices_product_effective",
        "product_prices",
        ["product_id", "price_type", "status", "effective_from"],
    )
    op.create_index("ix_product_prices_created", "product_prices", ["created_at"])

    op.create_table(
        "customer_price_reports",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("reporter_user_id", sa.Uuid(), nullable=True),
        sa.Column("city_id", sa.Uuid(), nullable=True),
        sa.Column("region_id", sa.Uuid(), nullable=True),
        sa.Column("assigned_to_user_id", sa.Uuid(), nullable=True),
        sa.Column("seller_name", sa.String(length=180), nullable=False),
        sa.Column("official_price_snapshot", sa.Numeric(precision=12, scale=2), nullable=True),
        sa.Column("official_price_currency", sa.String(length=3), nullable=True),
        sa.Column("actual_price", sa.Numeric(precision=12, scale=2), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("receipt_image_path", sa.String(length=512), nullable=True),
        sa.Column("report_date", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=24), server_default="SUBMITTED", nullable=False),
        sa.Column("investigation_outcome", sa.Text(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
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
            f"status IN ({REPORT_STATUSES})",
            name="ck_customer_price_reports_status",
        ),
        sa.CheckConstraint("actual_price > 0", name="ck_customer_price_reports_positive_price"),
        sa.CheckConstraint(
            "official_price_snapshot IS NULL OR official_price_snapshot >= 0",
            name="ck_customer_price_reports_nonnegative_official_price",
        ),
        sa.CheckConstraint(
            "length(currency) = 3",
            name="ck_customer_price_reports_currency_length",
        ),
        sa.ForeignKeyConstraint(["product_id"], ["products.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["reporter_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["city_id"], ["cities.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["region_id"], ["regions.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["assigned_to_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_customer_price_reports_status_created",
        "customer_price_reports",
        ["status", "created_at"],
    )
    op.create_index(
        "ix_customer_price_reports_product_created",
        "customer_price_reports",
        ["product_id", "created_at"],
    )
    op.create_index(
        "ix_customer_price_reports_city_created",
        "customer_price_reports",
        ["city_id", "created_at"],
    )
    op.create_index(
        "ix_customer_price_reports_assigned_status",
        "customer_price_reports",
        ["assigned_to_user_id", "status"],
    )

    op.create_table(
        "customer_price_report_history",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("report_id", sa.Uuid(), nullable=False),
        sa.Column("actor_user_id", sa.Uuid(), nullable=True),
        sa.Column("event_type", sa.String(length=24), nullable=False),
        sa.Column("previous_status", sa.String(length=24), nullable=True),
        sa.Column("new_status", sa.String(length=24), nullable=True),
        sa.Column("assigned_to_user_id", sa.Uuid(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("investigation_outcome", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["report_id"], ["customer_price_reports.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["actor_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["assigned_to_user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_customer_price_report_history_report_created",
        "customer_price_report_history",
        ["report_id", "created_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_customer_price_report_history_report_created",
        table_name="customer_price_report_history",
    )
    op.drop_table("customer_price_report_history")
    op.drop_index(
        "ix_customer_price_reports_assigned_status",
        table_name="customer_price_reports",
    )
    op.drop_index(
        "ix_customer_price_reports_city_created",
        table_name="customer_price_reports",
    )
    op.drop_index(
        "ix_customer_price_reports_product_created",
        table_name="customer_price_reports",
    )
    op.drop_index(
        "ix_customer_price_reports_status_created",
        table_name="customer_price_reports",
    )
    op.drop_table("customer_price_reports")

    op.drop_index("ix_product_prices_created", table_name="product_prices")
    op.drop_index("ix_product_prices_product_effective", table_name="product_prices")
    op.create_index(
        "ix_product_prices_product_effective",
        "product_prices",
        ["product_id", "effective_from"],
    )
    op.drop_constraint("ck_product_prices_effective_range", "product_prices", type_="check")
    op.drop_constraint("ck_product_prices_status", "product_prices", type_="check")
    op.drop_constraint("ck_product_prices_type", "product_prices", type_="check")
    op.drop_constraint(
        "fk_product_prices_updated_by_user_id_users",
        "product_prices",
        type_="foreignkey",
    )
    op.drop_column("product_prices", "updated_at")
    op.drop_column("product_prices", "updated_by_user_id")
    op.drop_column("product_prices", "status")
    op.drop_column("product_prices", "price_type")
