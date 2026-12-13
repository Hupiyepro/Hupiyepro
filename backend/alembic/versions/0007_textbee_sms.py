"""Add TextBee SMS logs and customer notification preferences.

Revision ID: 0007_textbee_sms
Revises: 0006_hubiye_pro
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007_textbee_sms"
down_revision: str | None = "0006_hubiye_pro"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("customer_profiles", sa.Column("sms_enabled", sa.Boolean(), server_default=sa.text("false"), nullable=False))
    op.add_column("customer_profiles", sa.Column("preferred_language", sa.String(length=8), server_default="en", nullable=False))
    op.create_table(
        "sms_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("recipient", sa.String(length=24), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("message_type", sa.String(length=64), nullable=False),
        sa.Column("provider", sa.String(length=32), nullable=False),
        sa.Column("provider_message_id", sa.String(length=128), nullable=True),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("language", sa.String(length=8), nullable=True),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.CheckConstraint(
            "status IN ('PENDING', 'DISPATCHED', 'SENT', 'DELIVERED', 'FAILED', 'UNKNOWN')",
            name="ck_sms_logs_status",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_sms_logs_status_created", "sms_logs", ["status", "created_at"])
    op.create_index("ix_sms_logs_provider_message", "sms_logs", ["provider_message_id"])
    op.create_index("ix_sms_logs_recipient_created", "sms_logs", ["recipient", "created_at"])
    op.create_index("ix_sms_logs_user_id", "sms_logs", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_sms_logs_user_id", table_name="sms_logs")
    op.drop_index("ix_sms_logs_recipient_created", table_name="sms_logs")
    op.drop_index("ix_sms_logs_provider_message", table_name="sms_logs")
    op.drop_index("ix_sms_logs_status_created", table_name="sms_logs")
    op.drop_table("sms_logs")
    op.drop_column("customer_profiles", "preferred_language")
    op.drop_column("customer_profiles", "sms_enabled")
