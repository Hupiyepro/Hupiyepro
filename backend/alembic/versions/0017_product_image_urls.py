"""Add external product image URLs.

Revision ID: 0017_product_image_urls
Revises: 0016_registration_sample_catalog_fields
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0017_product_image_urls"
down_revision: str | None = "0016_registration_sample_catalog_fields"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("products") as batch_op:
        batch_op.add_column(sa.Column("primary_image_url", sa.String(length=2048), nullable=True))
        batch_op.add_column(sa.Column("secondary_image_url", sa.String(length=2048), nullable=True))


def downgrade() -> None:
    populated_urls = op.get_bind().execute(
        sa.text(
            "SELECT COUNT(*) FROM products "
            "WHERE primary_image_url IS NOT NULL OR secondary_image_url IS NOT NULL"
        )
    ).scalar_one()
    if populated_urls:
        raise RuntimeError("Refusing to discard populated product image URLs")
    with op.batch_alter_table("products") as batch_op:
        batch_op.drop_column("secondary_image_url")
        batch_op.drop_column("primary_image_url")
