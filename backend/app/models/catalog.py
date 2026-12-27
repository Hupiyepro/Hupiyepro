from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import (
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Table,
    Text,
    UniqueConstraint,
    Uuid,
    func,
    literal_column,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base

if TYPE_CHECKING:
    from app.models.activity import ProductScan, QualityInspection
    from app.models.geography import City
    from app.models.identity import User


product_cities_product_id = Column(
    "product_id",
    Uuid(as_uuid=True),
    ForeignKey("products.id", ondelete="CASCADE"),
    primary_key=True,
)
product_cities_city_id = Column(
    "city_id",
    Uuid(as_uuid=True),
    ForeignKey("cities.id", ondelete="RESTRICT"),
    primary_key=True,
)
product_cities = Table(
    "product_cities",
    Base.metadata,
    product_cities_product_id,
    product_cities_city_id,
    Index("ix_product_cities_city_id", product_cities_city_id),
)


class ProductCategory(Base):
    __tablename__ = "product_categories"
    __table_args__ = (
        CheckConstraint("length(name) > 0", name="ck_product_categories_nonempty_name"),
        Index("ix_product_categories_parent", "parent_id"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    is_active: Mapped[bool] = mapped_column(default=True, server_default="true", nullable=False)
    parent_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("product_categories.id", ondelete="RESTRICT")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    parent: Mapped[ProductCategory | None] = relationship(
        remote_side="ProductCategory.id", back_populates="children"
    )
    children: Mapped[list[ProductCategory]] = relationship(back_populates="parent")
    products: Mapped[list[Product]] = relationship(back_populates="category")


class Manufacturer(Base):
    __tablename__ = "manufacturers"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(180), unique=True, nullable=False)
    country: Mapped[str | None] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(default=True, server_default="true", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    products: Mapped[list[Product]] = relationship(back_populates="manufacturer")


class RegistrationBatch(Base):
    __tablename__ = "registration_batches"
    __table_args__ = (
        CheckConstraint("total_quantity >= 0", name="ck_registration_batches_nonnegative_quantity"),
        CheckConstraint(
            "status IN ('DRAFT', 'PENDING_REVIEW', 'APPROVED', 'PARTIALLY_APPROVED', "
            "'REJECTED', 'SUSPENDED', 'RECALLED', 'CLOSED')",
            name="ck_registration_batches_status",
        ),
        Index("ix_registration_batches_registered", "registration_date"),
        Index("ix_registration_batches_status", "status"),
        Index("ix_registration_batches_importer_name", "importer_name"),
        Index("ix_registration_batches_submitted_by_user_id", "submitted_by_user_id"),
        Index(
            "uq_registration_batches_batch_number_lower",
            func.lower(literal_column("batch_number")),
            unique=True,
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    batch_number: Mapped[str] = mapped_column(String(100), unique=True, nullable=False)
    name: Mapped[str | None] = mapped_column(String(180))
    category_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("product_categories.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    manufacturer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("manufacturers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    importer_name: Mapped[str | None] = mapped_column(String(180))
    submitted_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    submitted_by_name: Mapped[str] = mapped_column(String(180), nullable=False)
    registration_date: Mapped[date] = mapped_column(Date, nullable=False)
    total_quantity: Mapped[int] = mapped_column(default=0, server_default="0", nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(
        String(20), default="DRAFT", server_default="DRAFT", nullable=False
    )
    created_by_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    category: Mapped[ProductCategory] = relationship()
    manufacturer: Mapped[Manufacturer] = relationship()
    created_by: Mapped[User] = relationship(foreign_keys=[created_by_user_id])
    products: Mapped[list[Product]] = relationship(back_populates="registration_batch")
    master_sample: Mapped[RegistrationBatchSample | None] = relationship(
        back_populates="registration_batch", uselist=False
    )


class RegistrationBatchSample(Base):
    __tablename__ = "registration_batch_samples"
    __table_args__ = (
        CheckConstraint(
            "expiry_date IS NULL OR manufacturing_date IS NULL "
            "OR expiry_date >= manufacturing_date",
            name="ck_registration_batch_samples_valid_dates",
        ),
        CheckConstraint(
            "product_quality IS NULL OR product_quality IN "
            "('premium', 'high', 'standard', 'low', 'poor')",
            name="ck_registration_batch_samples_product_quality",
        ),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    registration_batch_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("registration_batches.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    name: Mapped[str] = mapped_column(String(180), nullable=False)
    brand: Mapped[str] = mapped_column(String(120), nullable=False)
    country_of_origin: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    image_path: Mapped[str] = mapped_column(String(512), nullable=False)
    manufacturing_date: Mapped[date | None] = mapped_column(Date)
    expiry_date: Mapped[date | None] = mapped_column(Date)
    quality_information: Mapped[str | None] = mapped_column(Text)
    product_quality: Mapped[str | None] = mapped_column(String(16))
    importer_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("importers.id", ondelete="RESTRICT"), index=True
    )
    max_allowed_selling_price: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3), default="SOS", nullable=False)
    allowed_restrictions: Mapped[str | None] = mapped_column(Text)
    product_references: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    registration_batch: Mapped[RegistrationBatch] = relationship(
        back_populates="master_sample"
    )
    importer: Mapped[Importer | None] = relationship()
    products: Mapped[list[Product]] = relationship(back_populates="source_sample")


class Importer(Base):
    __tablename__ = "importers"

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(180), unique=True, nullable=False)
    country: Mapped[str | None] = mapped_column(String(120))
    is_active: Mapped[bool] = mapped_column(default=True, server_default="true", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    products: Mapped[list[Product]] = relationship(back_populates="importer")


class Product(Base):
    __tablename__ = "products"
    __table_args__ = (
        CheckConstraint(
            "publication_status IN "
            "('DRAFT', 'PENDING_REVIEW', 'APPROVED', 'REJECTED', 'SUSPENDED', 'RECALLED')",
            name="ck_products_publication_status",
        ),
        CheckConstraint(
            "product_quality IS NULL OR product_quality IN "
            "('premium', 'high', 'standard', 'low', 'poor')",
            name="ck_products_product_quality",
        ),
        Index("ix_products_publication_status_created", "publication_status", "created_at"),
        UniqueConstraint("product_code", name="uq_products_product_code"),
        UniqueConstraint("serial_number", name="uq_products_serial_number"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(180), nullable=False, index=True)
    product_code: Mapped[str] = mapped_column(String(64), nullable=False)
    serial_number: Mapped[str] = mapped_column(String(64), nullable=False)
    brand: Mapped[str | None] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(Text)
    category_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("product_categories.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    manufacturer_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("manufacturers.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    importer_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("importers.id", ondelete="RESTRICT"), index=True
    )
    country_of_origin: Mapped[str | None] = mapped_column(String(120))
    image_path: Mapped[str | None] = mapped_column(String(512))
    primary_image_url: Mapped[str | None] = mapped_column(String(2048))
    secondary_image_url: Mapped[str | None] = mapped_column(String(2048))
    registration_batch_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("registration_batches.id", ondelete="RESTRICT"),
        index=True,
    )
    source_sample_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("registration_batch_samples.id", ondelete="RESTRICT"),
        index=True,
    )
    quality_information: Mapped[str | None] = mapped_column(Text)
    product_quality: Mapped[str | None] = mapped_column(String(16))
    net_weight: Mapped[str | None] = mapped_column(String(80))
    packaging_information: Mapped[str | None] = mapped_column(Text)
    allowed_restrictions: Mapped[str | None] = mapped_column(Text)
    product_references: Mapped[str | None] = mapped_column(Text)
    created_by_user_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    approval_status: Mapped[str] = mapped_column(
        "publication_status",
        String(16),
        default="DRAFT",
        server_default="DRAFT",
        nullable=False,
    )
    is_active: Mapped[bool] = mapped_column(default=True, server_default="true", nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    category: Mapped[ProductCategory] = relationship(back_populates="products")
    manufacturer: Mapped[Manufacturer] = relationship(back_populates="products")
    importer: Mapped[Importer | None] = relationship(back_populates="products")
    batches: Mapped[list[ProductBatch]] = relationship(back_populates="product")
    serials: Mapped[list[ProductSerial]] = relationship(
        secondary="product_batches",
        primaryjoin="Product.id == ProductBatch.product_id",
        secondaryjoin="ProductBatch.id == ProductSerial.batch_id",
        viewonly=True,
    )
    prices: Mapped[list[ProductPrice]] = relationship(back_populates="product")
    approval_history: Mapped[list[ProductApprovalHistory]] = relationship(back_populates="product")
    qr_code: Mapped[ProductQrCode | None] = relationship(
        back_populates="product", uselist=False
    )
    available_cities: Mapped[list[City]] = relationship(secondary=product_cities)
    registration_batch: Mapped[RegistrationBatch | None] = relationship(
        back_populates="products"
    )
    source_sample: Mapped[RegistrationBatchSample | None] = relationship(
        back_populates="products"
    )


class ProductQrCode(Base):
    __tablename__ = "product_qr_codes"
    __table_args__ = (
        CheckConstraint(
            "qr_revoked_at IS NULL OR qr_active = false",
            name="ck_product_qr_codes_revoked_inactive",
        ),
        UniqueConstraint("product_id", name="uq_product_qr_codes_product_id"),
        UniqueConstraint("token_hash", name="uq_product_qr_codes_token_hash"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="CASCADE"), nullable=False
    )
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    image_path: Mapped[str] = mapped_column(String(512), nullable=False)
    qr_active: Mapped[bool] = mapped_column(default=False, server_default="false", nullable=False)
    qr_activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    qr_revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    qr_revoked_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    qr_revocation_reason: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    product: Mapped[Product] = relationship(back_populates="qr_code")


class ProductBatch(Base):
    __tablename__ = "product_batches"
    __table_args__ = (
        CheckConstraint("quantity >= 0", name="ck_product_batches_nonnegative_quantity"),
        CheckConstraint(
            "quality_status IN ('PENDING', 'PASSED', 'FAILED')",
            name="ck_product_batches_quality_status",
        ),
        CheckConstraint(
            "inspection_status IN ('NOT_INSPECTED', 'PENDING', 'PASSED', 'FAILED')",
            name="ck_product_batches_inspection_status",
        ),
        Index("ix_product_batches_expiry", "expiry_date"),
        UniqueConstraint("product_id", "batch_code", name="uq_product_batches_product_code"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    batch_code: Mapped[str] = mapped_column(String(100), nullable=False)
    manufacture_date: Mapped[date | None] = mapped_column(Date)
    expiry_date: Mapped[date | None] = mapped_column(Date)
    quantity: Mapped[int] = mapped_column(default=0, server_default="0", nullable=False)
    quality_status: Mapped[str] = mapped_column(
        String(16), default="PENDING", server_default="PENDING", nullable=False
    )
    inspection_status: Mapped[str] = mapped_column(
        String(16), default="NOT_INSPECTED", server_default="NOT_INSPECTED", nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    product: Mapped[Product] = relationship(back_populates="batches")
    serials: Mapped[list[ProductSerial]] = relationship(back_populates="batch")
    quality_inspections: Mapped[list[QualityInspection]] = relationship(back_populates="batch")


class ProductSerial(Base):
    __tablename__ = "product_serials"
    __table_args__ = (
        Index("ix_product_serials_batch", "batch_id"),
        UniqueConstraint("qr_token_hash", name="uq_product_serials_qr_token_hash"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    batch_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("product_batches.id", ondelete="RESTRICT"), nullable=False
    )
    serial_number: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    qr_token_hash: Mapped[str | None] = mapped_column(String(64))
    qr_image_path: Mapped[str | None] = mapped_column(String(512))
    qr_active: Mapped[bool] = mapped_column(default=False, server_default="false", nullable=False)
    qr_activated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    qr_revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    qr_revoked_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    qr_revocation_reason: Mapped[str | None] = mapped_column(String(500))
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    batch: Mapped[ProductBatch] = relationship(back_populates="serials")
    product: Mapped[Product] = relationship(
        secondary="product_batches",
        primaryjoin="ProductSerial.batch_id == ProductBatch.id",
        secondaryjoin="ProductBatch.product_id == Product.id",
        viewonly=True,
        uselist=False,
    )
    scans: Mapped[list[ProductScan]] = relationship(back_populates="product_serial")


class ProductApprovalHistory(Base):
    __tablename__ = "product_approval_history"
    __table_args__ = (
        CheckConstraint(
            "action IN ('CREATE', 'EDIT', 'SUBMIT', 'APPROVE', 'REJECT', 'SUSPEND', 'RECALL', 'PUBLISH')",
            name="ck_product_approval_history_action",
        ),
        Index("ix_product_approval_history_product_created", "product_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    actor_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    action: Mapped[str] = mapped_column(String(16), nullable=False)
    previous_status: Mapped[str] = mapped_column(String(16), nullable=False)
    new_status: Mapped[str] = mapped_column(String(16), nullable=False)
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    product: Mapped[Product] = relationship(back_populates="approval_history")


class ProductPrice(Base):
    __tablename__ = "product_prices"
    __table_args__ = (
        CheckConstraint("official_mrp >= 0", name="ck_product_prices_nonnegative_mrp"),
        CheckConstraint("length(currency) = 3", name="ck_product_prices_currency_length"),
        CheckConstraint(
            "price_type IN ('MAXIMUM_RETAIL', 'WHOLESALE', 'APPROVED_SELLING')",
            name="ck_product_prices_type",
        ),
        CheckConstraint("status IN ('ACTIVE', 'INACTIVE')", name="ck_product_prices_status"),
        CheckConstraint(
            "effective_until IS NULL OR effective_until > effective_from",
            name="ck_product_prices_effective_range",
        ),
        Index(
            "ix_product_prices_product_effective",
            "product_id",
            "price_type",
            "status",
            "effective_from",
        ),
        Index("ix_product_prices_created", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid4)
    product_id: Mapped[UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("products.id", ondelete="RESTRICT"), nullable=False
    )
    official_mrp: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False)
    effective_from: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    effective_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    price_type: Mapped[str] = mapped_column(
        String(24), default="MAXIMUM_RETAIL", server_default="MAXIMUM_RETAIL", nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(16), default="ACTIVE", server_default="ACTIVE", nullable=False
    )
    set_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    updated_by_user_id: Mapped[UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
    product: Mapped[Product] = relationship(back_populates="prices")
