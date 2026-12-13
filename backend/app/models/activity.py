from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base


class SmsLog(Base):
    __tablename__ = "sms_logs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('PENDING', 'DISPATCHED', 'SENT', 'DELIVERED', 'FAILED', 'UNKNOWN')",
            name="ck_sms_logs_status",
        ),
        Index("ix_sms_logs_status_created", "status", "created_at"),
        Index("ix_sms_logs_provider_message", "provider_message_id"),
        Index("ix_sms_logs_recipient_created", "recipient", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    recipient: Mapped[str] = mapped_column(String(24), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    message_type: Mapped[str] = mapped_column(String(64), nullable=False)
    provider: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_message_id: Mapped[str | None] = mapped_column(String(128))
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")
    error_message: Mapped[str | None] = mapped_column(Text)
    language: Mapped[str | None] = mapped_column(String(8))
    user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

if TYPE_CHECKING:
    from app.models.catalog import ProductBatch, ProductSerial
    from app.models.identity import User


class ProductScan(Base):
    __tablename__ = "product_scans"
    __table_args__ = (
        CheckConstraint(
            "result IN ('VERIFIED', 'NOT_APPROVED', 'EXPIRED', 'RECALLED', "
            "'SUSPENDED', 'INVALID_QR', 'SUSPICIOUS_QR', 'UNDER_INVESTIGATION', "
            "'SUSPICIOUS', 'UNKNOWN')",
            name="ck_product_scans_result",
        ),
        CheckConstraint(
            "scan_type IN ('CUSTOMER_QR_SCAN', 'ADMIN_VERIFICATION', 'SYSTEM_REGISTRATION')",
            name="ck_product_scans_scan_type",
        ),
        Index("ix_product_scans_scanned_at", "scanned_at"),
        Index("ix_product_scans_token_hash", "token_hash"),
        Index("uq_product_scans_idempotency_key", "idempotency_key", unique=True),
        Index("ix_product_scans_product_scanned", "product_id", "scanned_at"),
        Index("ix_product_scans_batch_scanned", "batch_id", "scanned_at"),
        Index("ix_product_scans_type_scanned", "scan_type", "scanned_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    product_serial_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("product_serials.id", ondelete="SET NULL"), index=True
    )
    product_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="SET NULL")
    )
    batch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("product_batches.id", ondelete="SET NULL")
    )
    city_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cities.id", ondelete="SET NULL"), index=True
    )
    scanned_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    scan_type: Mapped[str] = mapped_column(
        String(24), default="CUSTOMER_QR_SCAN", server_default="CUSTOMER_QR_SCAN", nullable=False
    )
    result: Mapped[str] = mapped_column(String(32), nullable=False)
    token_hash: Mapped[str | None] = mapped_column(String(64))
    idempotency_key: Mapped[UUID | None] = mapped_column(Uuid(as_uuid=True))
    verification_payload: Mapped[dict | None] = mapped_column(JSON)
    scanned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    product_serial: Mapped[ProductSerial | None] = relationship(back_populates="scans")


class QualityInspection(Base):
    __tablename__ = "quality_inspections"
    __table_args__ = (
        CheckConstraint(
            "result IN ('PASS', 'FAIL', 'PENDING')",
            name="ck_quality_inspections_result",
        ),
        Index("ix_quality_inspections_product_inspected", "product_id", "inspected_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    batch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("product_batches.id", ondelete="SET NULL")
    )
    inspector_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    result: Mapped[str] = mapped_column(String(16), nullable=False, default="PENDING")
    notes: Mapped[str | None] = mapped_column(Text)
    inspected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    batch: Mapped[ProductBatch | None] = relationship(back_populates="quality_inspections")


class SecurityAlert(Base):
    __tablename__ = "security_alerts"
    __table_args__ = (
        CheckConstraint(
            "severity IN ('LOW', 'MEDIUM', 'HIGH', 'CRITICAL')",
            name="ck_security_alerts_severity",
        ),
        CheckConstraint(
            "status IN ('OPEN', 'IN_REVIEW', 'RESOLVED')",
            name="ck_security_alerts_status",
        ),
        Index("ix_security_alerts_status_created", "status", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    product_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="SET NULL")
    )
    batch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("product_batches.id", ondelete="SET NULL")
    )
    alert_type: Mapped[str] = mapped_column(String(64), nullable=False)
    severity: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), default="OPEN", server_default="OPEN", nullable=False
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    created_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CustomerReport(Base):
    __tablename__ = "customer_reports"
    __table_args__ = (
        CheckConstraint(
            "status IN ('OPEN', 'IN_REVIEW', 'RESOLVED', 'DISMISSED')",
            name="ck_customer_reports_status",
        ),
        Index("ix_customer_reports_status_created", "status", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    product_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="SET NULL")
    )
    reporter_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    report_type: Mapped[str] = mapped_column(String(64), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), default="OPEN", server_default="OPEN", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CustomerPriceReport(Base):
    __tablename__ = "customer_price_reports"
    __table_args__ = (
        CheckConstraint(
            "status IN ('SUBMITTED', 'UNDER_REVIEW', 'INVESTIGATING', 'VERIFIED', "
            "'ACTION_REQUIRED', 'RESOLVED', 'REJECTED')",
            name="ck_customer_price_reports_status",
        ),
        CheckConstraint("actual_price > 0", name="ck_customer_price_reports_positive_price"),
        CheckConstraint(
            "official_price_snapshot IS NULL OR official_price_snapshot >= 0",
            name="ck_customer_price_reports_nonnegative_official_price",
        ),
        CheckConstraint("length(currency) = 3", name="ck_customer_price_reports_currency_length"),
        Index("ix_customer_price_reports_status_created", "status", "created_at"),
        Index("ix_customer_price_reports_product_created", "product_id", "created_at"),
        Index("ix_customer_price_reports_city_created", "city_id", "created_at"),
        Index("ix_customer_price_reports_assigned_status", "assigned_to_user_id", "status"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    reporter_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    city_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("cities.id", ondelete="SET NULL")
    )
    region_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("regions.id", ondelete="SET NULL")
    )
    assigned_to_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    seller_name: Mapped[str] = mapped_column(String(180), nullable=False)
    official_price_snapshot: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    official_price_currency: Mapped[str | None] = mapped_column(String(3))
    actual_price: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    receipt_image_path: Mapped[str | None] = mapped_column(String(512))
    report_date: Mapped[date] = mapped_column(Date, nullable=False)
    status: Mapped[str] = mapped_column(
        String(24), default="SUBMITTED", server_default="SUBMITTED", nullable=False
    )
    investigation_outcome: Mapped[str | None] = mapped_column(Text)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )


class CustomerPriceReportHistory(Base):
    __tablename__ = "customer_price_report_history"
    __table_args__ = (
        Index("ix_customer_price_report_history_report_created", "report_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    report_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("customer_price_reports.id", ondelete="CASCADE"),
        nullable=False,
    )
    actor_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    event_type: Mapped[str] = mapped_column(String(24), nullable=False)
    previous_status: Mapped[str | None] = mapped_column(String(24))
    new_status: Mapped[str | None] = mapped_column(String(24))
    assigned_to_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    note: Mapped[str | None] = mapped_column(Text)
    investigation_outcome: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ProductRecall(Base):
    __tablename__ = "product_recalls"
    __table_args__ = (
        CheckConstraint(
            "status IN ('ACTIVE', 'LIFTED')",
            name="ck_product_recalls_status",
        ),
        Index("ix_product_recalls_status_created", "status", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), default="ACTIVE", server_default="ACTIVE", nullable=False
    )
    announced_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    lifted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AuditLog(Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        Index("ix_audit_logs_event_created", "event_type", "created_at"),
        Index("ix_audit_logs_actor_created", "actor_user_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    actor_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    resource_type: Mapped[str | None] = mapped_column(String(64))
    resource_id: Mapped[str | None] = mapped_column(String(64))
    event_metadata: Mapped[dict | None] = mapped_column(JSON)
    ip_address: Mapped[str | None] = mapped_column(String(45))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    actor: Mapped[User | None] = relationship(back_populates="audit_logs")
