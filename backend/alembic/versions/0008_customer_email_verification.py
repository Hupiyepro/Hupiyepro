"""Add customer email verification state and hashed OTP challenges.

Revision ID: 0008_customer_email_verification
Revises: 0007_textbee_sms
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0008_customer_email_verification"
down_revision: str | None = "0007_textbee_sms"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "customer_profiles",
        sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_table(
        "email_verification_challenges",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("otp_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column("ip_address", sa.String(length=45), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "attempt_count >= 0",
            name="ck_email_verification_challenges_attempt_count",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "uq_email_verification_active_user",
        "email_verification_challenges",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("consumed_at IS NULL"),
        sqlite_where=sa.text("consumed_at IS NULL"),
    )
    op.create_index(
        "ix_email_verification_user_created",
        "email_verification_challenges",
        ["user_id", "created_at"],
    )
    op.create_index(
        "ix_email_verification_ip_created",
        "email_verification_challenges",
        ["ip_address", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_email_verification_ip_created", table_name="email_verification_challenges")
    op.drop_index("ix_email_verification_user_created", table_name="email_verification_challenges")
    op.drop_index("uq_email_verification_active_user", table_name="email_verification_challenges")
    op.drop_table("email_verification_challenges")
    op.drop_column("customer_profiles", "email_verified_at")
