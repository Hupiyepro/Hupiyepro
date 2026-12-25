"""Add structured product quality and packaging details.

Revision ID: 0015_product_quality_and_packaging
Revises: 0014_temporary_admin_password
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0015_product_quality_and_packaging"
down_revision: str | None = "0014_temporary_admin_password"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("products") as batch_op:
        batch_op.add_column(sa.Column("product_quality", sa.String(length=16), nullable=True))
        batch_op.add_column(sa.Column("net_weight", sa.String(length=80), nullable=True))
        batch_op.add_column(sa.Column("packaging_information", sa.Text(), nullable=True))
        batch_op.create_check_constraint(
            "ck_products_product_quality",
            "product_quality IS NULL OR product_quality IN "
            "('premium', 'high', 'standard', 'low', 'poor')",
        )


def downgrade() -> None:
    populated_values = op.get_bind().execute(
        sa.text(
            "SELECT COUNT(*) FROM products WHERE product_quality IS NOT NULL "
            "OR net_weight IS NOT NULL OR packaging_information IS NOT NULL"
        )
    ).scalar_one()
    if populated_values:
        raise RuntimeError(
            "Refusing to discard populated product quality or packaging fields"
        )
    with op.batch_alter_table("products") as batch_op:
        batch_op.drop_constraint("ck_products_product_quality", type_="check")
        batch_op.drop_column("packaging_information")
        batch_op.drop_column("net_weight")
        batch_op.drop_column("product_quality")
