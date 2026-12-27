from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SecretStr,
    ValidationInfo,
    field_validator,
    model_validator,
)

from app.image_urls import validate_product_image_url
from app.phone_numbers import normalize_public_phone_number
from app.security import is_common_password, validate_government_admin_password

_NET_WEIGHT_PATTERN = re.compile(
    r"^\s*((?:\d+(?:\.\d+)?|\.\d+))\s*(kg|g|mg|l|ml)\s*$",
    re.IGNORECASE,
)


def validate_net_weight(value: str | None) -> str | None:
    if value is None:
        return None
    match = _NET_WEIGHT_PATTERN.fullmatch(value)
    if match is None or Decimal(match.group(1)) <= 0:
        raise ValueError(
            "Net Weight must be a positive number with unit kg, g, mg, L, or ml"
        )
    unit = match.group(2).lower()
    canonical_unit = "L" if unit == "l" else unit
    return f"{match.group(1).strip()} {canonical_unit}"


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    username: str = Field(min_length=3, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    must_change_password: bool = False


class AdminPasswordChangeRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: SecretStr
    new_password: SecretStr
    confirm_password: SecretStr

    @field_validator("current_password", "new_password", "confirm_password")
    @classmethod
    def validate_password_length(cls, value: SecretStr, info: ValidationInfo) -> SecretStr:
        password = value.get_secret_value()
        if info.field_name == "current_password" and len(password) < 1:
            raise ValueError("Current password is required")
        if info.field_name == "current_password" and len(password) > 128:
            raise ValueError("Password cannot exceed 128 characters")
        if info.field_name != "current_password":
            validate_government_admin_password(password)
        return value

    @model_validator(mode="after")
    def validate_password_confirmation(self) -> AdminPasswordChangeRequest:
        if self.new_password != self.confirm_password:
            raise ValueError("Passwords do not match")
        return self


class RefreshRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    refresh_token: str = Field(min_length=1, max_length=4096)


class AdminProfile(BaseModel):
    username: str
    roles: list[str]
    permissions: list[str] = Field(default_factory=list)
    is_super_admin: bool = False
    must_change_password: bool = False


class AdminCityLocation(BaseModel):
    id: UUID
    name: str


class AdminRegionLocation(BaseModel):
    id: UUID
    name: str
    cities: list[AdminCityLocation] = Field(default_factory=list)


class AdminLocationsResponse(BaseModel):
    regions: list[AdminRegionLocation]


class AdminRegionWrite(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120)


class AdminCityWrite(AdminRegionWrite):
    region_id: UUID


class RegisteredCustomerItem(BaseModel):
    id: UUID
    full_name: str
    phone_number: str | None
    email: str | None
    registration_date: datetime
    account_status: Literal["ACTIVE", "SUSPENDED"]


class RegisteredCustomerListResponse(BaseModel):
    items: list[RegisteredCustomerItem]
    page: int
    page_size: int
    total: int


class RegisteredCustomerDetail(BaseModel):
    id: UUID
    username: str
    full_name: str
    phone_number: str | None
    email: str | None
    registration_date: datetime
    account_status: Literal["ACTIVE", "SUSPENDED"]
    phone_verified_at: datetime | None
    city_id: UUID | None
    city: str | None
    region: str | None


class AdminUserItem(BaseModel):
    id: UUID
    username: str
    display_name: str | None = None
    full_name: str | None = None
    email: str | None = None
    phone_number: str | None = None
    roles: list[str]
    role_id: UUID | None = None
    is_super_admin: bool = False
    account_status: Literal["ACTIVE", "SUSPENDED"]
    registration_date: datetime


class AdminUserListResponse(BaseModel):
    items: list[AdminUserItem]
    page: int
    page_size: int
    total: int


class BatchSubmitterItem(BaseModel):
    id: UUID
    username: str
    display_name: str | None


class BatchSubmitterListResponse(BaseModel):
    items: list[BatchSubmitterItem]
    page: int
    page_size: int
    total: int


class AdminUserDetail(BaseModel):
    id: UUID
    username: str
    full_name: str | None = None
    email: str | None = None
    phone_number: str | None = None
    roles: list[str]
    role_id: UUID | None = None
    is_super_admin: bool = False
    account_status: Literal["ACTIVE", "SUSPENDED"]
    registration_date: datetime
    failed_login_attempts: int
    locked_until: datetime | None
    customer_profile: RegisteredCustomerDetail | None


class AdminRolePermissions(BaseModel):
    id: UUID
    name: str
    display_name: str
    description: str
    scope: Literal["GOVERNMENT", "CUSTOMER"]
    permissions: list[str]
    is_active: bool
    is_super_admin: bool
    created_by: str | None = None
    created_at: datetime
    updated_at: datetime


class PermissionCatalogItem(BaseModel):
    key: str
    module: str
    module_label: str
    action: str
    label: str


class RoleWrite(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=2000)
    permission_keys: list[str] = Field(default_factory=list, max_length=120)
    is_active: bool = True


class GovernmentStaffCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    full_name: str = Field(min_length=2, max_length=180)
    email: str = Field(min_length=3, max_length=254)
    phone_number: str = Field(min_length=7, max_length=24)
    username: str = Field(min_length=3, max_length=64, pattern=r"^[a-z0-9._-]+$")
    password: str = Field(max_length=128)
    confirm_password: str = Field(max_length=128)
    role_id: UUID
    is_active: bool = True

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
            raise ValueError("Enter a valid email address")
        return normalized

    @field_validator("password", "confirm_password")
    @classmethod
    def validate_admin_password(cls, value: str) -> str:
        return validate_government_admin_password(value)

    @field_validator("phone_number")
    @classmethod
    def normalize_phone_number(cls, value: str) -> str:
        normalized = value.strip()
        if not re.fullmatch(r"\+?[0-9][0-9 ()-]{5,22}[0-9]", normalized):
            raise ValueError("Enter a valid phone number")
        digits = "".join(character for character in normalized if character.isdigit())
        return f"+{digits}" if normalized.startswith("+") else digits

    @model_validator(mode="after")
    def validate_password_confirmation(self) -> GovernmentStaffCreate:
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match")
        return self


class GovernmentStaffUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    full_name: str | None = Field(default=None, min_length=2, max_length=180)
    email: str | None = Field(default=None, min_length=3, max_length=254)
    phone_number: str | None = Field(default=None, min_length=7, max_length=24)
    username: str | None = Field(default=None, min_length=3, max_length=64, pattern=r"^[a-z0-9._-]+$")
    password: str | None = Field(default=None, max_length=128)
    confirm_password: str | None = Field(default=None, max_length=128)
    role_id: UUID | None = None
    is_active: bool | None = None

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
            raise ValueError("Enter a valid email address")
        return normalized

    @field_validator("password", "confirm_password")
    @classmethod
    def validate_admin_password(cls, value: str | None) -> str | None:
        if value is not None:
            return validate_government_admin_password(value)
        return value

    @field_validator("phone_number")
    @classmethod
    def normalize_phone_number(cls, value: str | None) -> str | None:
        if value is None:
            return value
        normalized = value.strip()
        if not re.fullmatch(r"\+?[0-9][0-9 ()-]{5,22}[0-9]", normalized):
            raise ValueError("Enter a valid phone number")
        digits = "".join(character for character in normalized if character.isdigit())
        return f"+{digits}" if normalized.startswith("+") else digits

    @model_validator(mode="after")
    def validate_password_confirmation(self) -> GovernmentStaffUpdate:
        if self.password is not None and self.password != self.confirm_password:
            raise ValueError("Passwords do not match")
        if self.confirm_password is not None and self.password is None:
            raise ValueError("Password is required when confirmation is provided")
        return self


class AdminUserRoleUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    role_names: list[str] = Field(min_length=1, max_length=1)


class AdminUserStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: bool


class DashboardStats(BaseModel):
    total_products: int
    scans_last_7_days: int
    open_security_alerts: int
    expired_batches: int


class ScanActivity(BaseModel):
    date: str
    count: int


class ProductStatusCounts(BaseModel):
    registered: int
    published: int
    pending_review: int
    rejected: int
    suspended: int
    recalled: int


class DashboardWorkflowProgress(BaseModel):
    submitted_products: int
    total_products: int
    decided_products: int
    total_submitted_products: int
    inspected_batches: int
    total_batches: int


class RecentScan(BaseModel):
    id: str
    product: str
    result: str
    scanned_at: str
    city: str | None


class AdminDashboard(BaseModel):
    stats: DashboardStats
    scan_activity: list[ScanActivity]
    product_status: ProductStatusCounts
    workflow_progress: DashboardWorkflowProgress
    recent_scans: list[RecentScan]


class ProductCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=180)
    brand: str = Field(min_length=1, max_length=120)
    category_id: UUID
    manufacturer_id: UUID
    importer_id: UUID | None = None
    country_of_origin: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=10000)
    quality_information: str | None = Field(default=None, max_length=10000)
    product_quality: Literal["premium", "high", "standard", "low", "poor"] | None = None
    net_weight: str | None = Field(default=None, max_length=80)
    packaging_information: str | None = Field(default=None, max_length=10000)
    primary_image_url: str | None = Field(default=None, max_length=2048)
    secondary_image_url: str | None = Field(default=None, max_length=2048)

    @field_validator("net_weight")
    @classmethod
    def validate_net_weight_value(cls, value: str | None) -> str | None:
        return validate_net_weight(value)

    @field_validator("primary_image_url", "secondary_image_url", mode="plain")
    @classmethod
    def validate_image_url(cls, value: object) -> str | None:
        return validate_product_image_url(value)


class ProductUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=180)
    brand: str | None = Field(default=None, min_length=1, max_length=120)
    category_id: UUID | None = None
    manufacturer_id: UUID | None = None
    importer_id: UUID | None = None
    country_of_origin: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=10000)
    quality_information: str | None = Field(default=None, max_length=10000)
    product_quality: Literal["premium", "high", "standard", "low", "poor"] | None = None
    net_weight: str | None = Field(default=None, max_length=80)
    packaging_information: str | None = Field(default=None, max_length=10000)
    primary_image_url: str | None = Field(default=None, max_length=2048)
    secondary_image_url: str | None = Field(default=None, max_length=2048)

    @field_validator("net_weight")
    @classmethod
    def validate_net_weight_value(cls, value: str | None) -> str | None:
        return validate_net_weight(value)

    @field_validator("primary_image_url", "secondary_image_url", mode="plain")
    @classmethod
    def validate_image_url(cls, value: object) -> str | None:
        return validate_product_image_url(value)


class ProductCitiesUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    city_ids: list[UUID] = Field(max_length=1000)

    @model_validator(mode="after")
    def validate_unique_city_ids(self) -> ProductCitiesUpdate:
        if len(set(self.city_ids)) != len(self.city_ids):
            raise ValueError("City identifiers must be unique")
        return self


class ProductCityResponse(BaseModel):
    id: UUID
    name: str
    region_id: UUID
    region: str


class ProductCitiesResponse(BaseModel):
    product_id: UUID
    cities: list[ProductCityResponse]


class ProductReference(BaseModel):
    id: UUID
    name: str


class ProductListItem(BaseModel):
    id: UUID
    product_code: str
    serial_number: str
    name: str
    brand: str | None
    category: ProductReference
    manufacturer: ProductReference
    importer: ProductReference | None
    country_of_origin: str | None
    approval_status: str
    is_active: bool
    has_image: bool
    image_url: str | None
    primary_image_url: str | None = None
    secondary_image_url: str | None = None
    batch_count: int
    latest_batch_code: str | None
    qr_generated: bool
    qr_active: bool
    qr_revoked_at: datetime | None
    qr_revocation_reason: str | None
    qr_download_url: str | None
    qr_created_at: datetime | None
    created_at: datetime


class ProductListResponse(BaseModel):
    items: list[ProductListItem]
    page: int
    page_size: int
    total: int


class ProductSerialResponse(BaseModel):
    id: UUID
    serial_number: str
    qr_active: bool
    qr_revoked_at: datetime | None = None
    qr_revocation_reason: str | None = None
    qr_download_url: str | None


class ProductQrListItem(BaseModel):
    id: UUID
    product_id: UUID
    product_name: str
    product_code: str
    serial_number: str
    qr_active: bool
    qr_revoked_at: datetime | None
    qr_revocation_reason: str | None
    qr_download_url: str | None
    created_at: datetime


class VerifyProductRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    token: str = Field(min_length=1, max_length=2048)
    request_id: UUID


PriceType = Literal["MAXIMUM_RETAIL", "WHOLESALE", "APPROVED_SELLING"]
PriceReportStatus = Literal[
    "SUBMITTED",
    "UNDER_REVIEW",
    "INVESTIGATING",
    "VERIFIED",
    "ACTION_REQUIRED",
    "RESOLVED",
    "REJECTED",
]


class PublicOfficialPrice(BaseModel):
    price_type: PriceType
    amount: Decimal
    currency: str
    effective_from: datetime
    effective_until: datetime | None


class VerificationProduct(BaseModel):
    id: UUID
    name: str
    serial_number: str
    category: str
    brand: str | None
    quality_information: str | None = None
    product_quality: Literal["premium", "high", "standard", "low", "poor"] | None = None
    net_weight: str | None = None
    packaging_information: str | None = None
    description: str | None = None
    manufacturer: str
    importer: str | None = None
    country_of_origin: str | None
    image_url: str | None
    primary_image_url: str | None = None
    secondary_image_url: str | None = None
    approval_status: str
    quality_status: str
    official_mrp: Decimal | None
    currency: str | None
    official_prices: list[PublicOfficialPrice] = Field(default_factory=list)


class VerificationBatch(BaseModel):
    id: UUID
    batch_code: str
    manufacture_date: date | None = None
    expiry_date: date | None
    quality_status: str
    inspection_status: str
    inspection_result: str | None


class VerificationResponse(BaseModel):
    scan_id: UUID
    result: str
    message: str
    verification_date: datetime
    approval_status: str | None = None
    expiry_date: date | None = None
    product: VerificationProduct | None
    batch: VerificationBatch | None
    serial_number: str | None
    repeated_scan: bool = False
    repeated_scan_count: int = 0


class SerialVerificationResponse(BaseModel):
    result: str
    message: str
    verification_date: datetime
    approval_status: str | None = None
    expiry_date: date | None = None
    product: VerificationProduct | None
    batch: VerificationBatch | None
    serial_number: str | None


class CustomerScanHistoryResponse(BaseModel):
    items: list[VerificationResponse]
    page: int
    page_size: int
    total: int


class AdminScanItem(BaseModel):
    id: UUID
    result: str
    scan_type: str
    scanned_at: datetime
    product_name: str | None
    product_code: str | None
    product_image_url: str | None
    primary_image_url: str | None = None
    secondary_image_url: str | None = None
    batch_code: str | None
    serial_number: str | None
    qr_status: str
    approval_status: str | None
    customer_id: UUID | None
    repeat_count: int


class AdminScanListResponse(BaseModel):
    items: list[AdminScanItem]
    page: int
    page_size: int
    total: int


class AdminAuditLogItem(BaseModel):
    id: UUID
    event_type: str
    actor_username: str | None
    resource_type: str | None
    resource_id: str | None
    metadata: dict | None
    created_at: datetime


class AdminAuditLogListResponse(BaseModel):
    items: list[AdminAuditLogItem]
    page: int
    page_size: int
    total: int


class QRRevocationRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    reason: str = Field(min_length=3, max_length=500)


class ProductBatchResponse(BaseModel):
    id: UUID
    batch_code: str
    manufacture_date: date | None
    expiry_date: date | None
    quantity: int
    quality_status: str
    inspection_status: str
    serials: list[ProductSerialResponse]


class ProductApprovalEvent(BaseModel):
    id: UUID
    actor_username: str | None
    action: str
    previous_status: str
    new_status: str
    note: str | None
    created_at: datetime


class ProductPriceDetail(BaseModel):
    price_type: PriceType
    official_mrp: Decimal
    currency: str
    effective_from: datetime
    effective_until: datetime | None
    status: Literal["ACTIVE", "INACTIVE"]


class ProductInspectionDetail(BaseModel):
    id: UUID
    batch_code: str | None
    result: Literal["PASS", "FAIL", "PENDING"]
    notes: str | None
    inspected_at: datetime


class ProductDetail(ProductListItem):
    description: str | None
    quality_information: str | None
    product_quality: Literal["premium", "high", "standard", "low", "poor"] | None = None
    net_weight: str | None = None
    packaging_information: str | None = None
    updated_at: datetime
    batches: list[ProductBatchResponse]
    approval_history: list[ProductApprovalEvent]
    prices: list[ProductPriceDetail]
    inspections: list[ProductInspectionDetail]


class RegistrationBatchInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    batch_number: str = Field(min_length=1, max_length=100)
    name: str | None = Field(default=None, max_length=180)
    importer_name: str | None = Field(default=None, min_length=1, max_length=180)
    submitted_by_user_id: UUID | None = None
    category_id: UUID
    manufacturer_id: UUID
    registration_date: date
    total_quantity: int | None = Field(default=None, gt=0)
    notes: str | None = Field(default=None, max_length=10000)

    @model_validator(mode="after")
    def reject_null_total_quantity(self) -> RegistrationBatchInput:
        if "total_quantity" in self.model_fields_set and self.total_quantity is None:
            raise ValueError("Total quantity must be a positive integer")
        return self


class RegistrationBatchSampleCreateInput(RegistrationBatchInput):
    importer_name: str = Field(min_length=1, max_length=180)
    total_quantity: int = Field(gt=0)


class RegistrationBatchMasterSampleInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=180)
    brand: str = Field(min_length=1, max_length=120)
    country_of_origin: str = Field(min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=10000)
    manufacturing_date: date | None = None
    expiry_date: date | None = None
    quality_information: str | None = Field(default=None, max_length=10000)
    product_quality: Literal["premium", "high", "standard", "low", "poor"] | None = None
    importer_id: UUID | None = None
    max_allowed_selling_price: Decimal | None = Field(
        default=None, gt=0, max_digits=12, decimal_places=2
    )
    currency: str = Field(
        default="SOS", min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$"
    )
    allowed_restrictions: str | None = Field(default=None, max_length=10000)
    product_references: str | None = Field(default=None, max_length=10000)

    @model_validator(mode="after")
    def validate_sample_dates(self) -> RegistrationBatchMasterSampleInput:
        if (
            self.manufacturing_date
            and self.expiry_date
            and self.expiry_date < self.manufacturing_date
        ):
            raise ValueError("Expiry date must be on or after the manufacturing date")
        return self


class RegistrationBatchGenerateInput(BaseModel):
    model_config = ConfigDict(extra="forbid")

    quantity: int = Field(gt=0, le=10000)


class RegistrationBatchRejectRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    reason: str = Field(min_length=1, max_length=2000)


class RegistrationBatchSelectedApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_ids: list[UUID] = Field(min_length=1, max_length=1000)

    @model_validator(mode="after")
    def validate_unique_product_ids(self) -> RegistrationBatchSelectedApprovalRequest:
        if len(set(self.product_ids)) != len(self.product_ids):
            raise ValueError("Selected product identifiers must be unique")
        return self


class RegistrationBatchProductInput(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    existing_product_id: UUID | None = None
    name: str | None = Field(default=None, min_length=1, max_length=180)
    brand: str | None = Field(default=None, min_length=1, max_length=120)
    category_id: UUID | None = None
    manufacturer_id: UUID | None = None
    country_of_origin: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=10000)
    manufacturing_date: date | None = None
    expiry_date: date | None = None
    quality_information: str | None = Field(default=None, max_length=10000)
    max_allowed_selling_price: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    currency: str = Field(default="SOS", min_length=3, max_length=3, pattern=r"^[A-Za-z]{3}$")
    allowed_restrictions: str | None = Field(default=None, max_length=10000)
    product_references: str | None = Field(default=None, max_length=10000)

    @model_validator(mode="after")
    def validate_registration_product(self) -> RegistrationBatchProductInput:
        if self.existing_product_id is not None:
            if any(
                value is not None
                for value in (
                    self.name,
                    self.brand,
                    self.category_id,
                    self.manufacturer_id,
                    self.country_of_origin,
                    self.description,
                    self.manufacturing_date,
                    self.expiry_date,
                    self.quality_information,
                    self.max_allowed_selling_price,
                    self.allowed_restrictions,
                    self.product_references,
                )
            ):
                raise ValueError("Existing products must be submitted by identifier only")
            return self
        if not self.name or not self.brand or not self.country_of_origin:
            raise ValueError("New products require a name, brand, and country of origin")
        if (
            self.manufacturing_date
            and self.expiry_date
            and self.expiry_date < self.manufacturing_date
        ):
            raise ValueError("Expiry date must be on or after the manufacturing date")
        return self


class RegistrationBatchUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(default=None, max_length=180)
    importer_name: str | None = Field(default=None, min_length=1, max_length=180)
    submitted_by_user_id: UUID | None = None
    category_id: UUID | None = None
    manufacturer_id: UUID | None = None
    registration_date: date | None = None
    notes: str | None = Field(default=None, max_length=10000)
    total_quantity: int | None = Field(default=None, gt=0)
    status: Literal[
        "DRAFT",
        "PENDING_REVIEW",
        "APPROVED",
        "PARTIALLY_APPROVED",
        "REJECTED",
        "SUSPENDED",
        "RECALLED",
        "CLOSED",
    ] | None = None

    @model_validator(mode="after")
    def reject_null_total_quantity(self) -> RegistrationBatchUpdate:
        if "total_quantity" in self.model_fields_set and self.total_quantity is None:
            raise ValueError("Total quantity must be a positive integer")
        return self


class RegistrationBatchProductResponse(BaseModel):
    id: UUID
    product_code: str
    serial_number: str
    name: str
    brand: str | None
    category: ProductReference
    manufacturer: ProductReference
    country_of_origin: str | None
    description: str | None
    image_url: str | None
    primary_image_url: str | None = None
    secondary_image_url: str | None = None
    approval_status: str
    is_active: bool
    qr_active: bool
    qr_revoked_at: datetime | None
    qr_generated: bool
    printable: bool
    printability_issues: list[str]
    previously_printed: bool
    manufacturing_date: date | None
    expiry_date: date | None
    quality_status: str | None
    quality_information: str | None
    product_quality: Literal["premium", "high", "standard", "low", "poor"] | None = None
    max_allowed_selling_price: Decimal | None
    currency: str | None
    allowed_restrictions: str | None
    product_references: str | None
    created_at: datetime


class RegistrationBatchResponse(BaseModel):
    id: UUID
    batch_number: str
    name: str | None
    product_name: str | None
    importer_name: str | None
    submitted_by_user_id: UUID | None
    submitted_by_name: str
    category: ProductReference
    manufacturer: ProductReference
    registration_date: date
    notes: str | None
    status: str
    total_quantity: int
    total_product_count: int
    generated_products: int
    approved_products: int
    draft_products: int
    pending_products: int
    rejected_products: int
    suspended_products: int
    recalled_products: int
    master_product_name: str | None
    created_by_username: str
    created_at: datetime
    updated_at: datetime


class RegistrationBatchApprovalHistoryItem(BaseModel):
    id: UUID
    product_id: UUID
    product_code: str
    product_name: str
    action: str
    previous_status: str
    new_status: str
    actor_username: str | None
    note: str | None
    created_at: datetime


class RegistrationBatchDetail(RegistrationBatchResponse):
    master_sample: RegistrationBatchMasterSampleResponse | None = None
    products: list[RegistrationBatchProductResponse]


class RegistrationBatchApprovalResponse(RegistrationBatchDetail):
    approval_message: str


class RegistrationBatchMasterSampleResponse(BaseModel):
    id: UUID
    name: str
    brand: str
    country_of_origin: str
    description: str | None
    image_url: str
    manufacturing_date: date | None
    expiry_date: date | None
    quality_information: str | None
    product_quality: Literal["premium", "high", "standard", "low", "poor"] | None = None
    importer_id: UUID | None = None
    importer_name: str | None = None
    max_allowed_selling_price: Decimal | None
    currency: str
    allowed_restrictions: str | None
    product_references: str | None
    created_at: datetime
    updated_at: datetime


class RegistrationBatchCandidate(BaseModel):
    id: UUID
    product_code: str
    serial_number: str
    name: str
    brand: str | None
    category: ProductReference
    manufacturer: ProductReference
    approval_status: str
    qr_active: bool


class CategoryCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=120)
    parent_id: UUID | None = None


class CategoryResponse(BaseModel):
    id: UUID
    name: str
    parent_id: UUID | None
    is_active: bool


class OrganizationCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str = Field(min_length=1, max_length=180)
    country: str | None = Field(default=None, max_length=120)


class OrganizationUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    name: str | None = Field(default=None, min_length=1, max_length=180)
    country: str | None = Field(default=None, max_length=120)
    is_active: bool | None = None


class OrganizationResponse(BaseModel):
    id: UUID
    name: str
    country: str | None
    is_active: bool


class ProductApprovalRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    action: str = Field(
        pattern=r"^(SUBMIT|APPROVE|REJECT|SUSPEND|RECALL|PUBLISH)$"
    )
    note: str | None = Field(default=None, max_length=2000)


class ProductBatchCreate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    batch_code: str = Field(min_length=1, max_length=100)
    manufacture_date: date | None = None
    expiry_date: date | None = None
    quantity: int = Field(gt=0, le=1000)
    quality_status: str = Field(default="PENDING", pattern=r"^(PENDING|PASSED|FAILED)$")
    inspection_status: str = Field(
        default="NOT_INSPECTED",
        pattern=r"^(NOT_INSPECTED|PENDING|PASSED|FAILED)$",
    )
    serial_numbers: list[Annotated[str, Field(min_length=1, max_length=128)]] | None = Field(
        default=None,
        min_length=1,
        max_length=1000,
    )

    @model_validator(mode="after")
    def validate_package_serials(self) -> ProductBatchCreate:
        if self.expiry_date and self.manufacture_date and self.expiry_date < self.manufacture_date:
            raise ValueError("Expiry date must be on or after the manufacturing date")
        if self.serial_numbers is not None:
            if len(self.serial_numbers) != self.quantity:
                raise ValueError("Provide exactly one serial number for each package")
            if len(set(self.serial_numbers)) != len(self.serial_numbers):
                raise ValueError("Serial numbers must be unique within the batch")
        return self


class ProductBatchUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    manufacture_date: date | None = None
    expiry_date: date | None = None
    quality_status: str | None = Field(default=None, pattern=r"^(PENDING|PASSED|FAILED)$")
    inspection_status: str | None = Field(
        default=None, pattern=r"^(NOT_INSPECTED|PENDING|PASSED|FAILED)$"
    )


class BatchListItem(BaseModel):
    id: UUID
    product_id: UUID
    product_name: str
    manufacturer_name: str
    batch_code: str
    manufacture_date: date | None
    expiry_date: date | None
    quantity: int
    quality_status: str
    inspection_status: str
    serial_count: int
    created_at: datetime


class CustomerRegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=2, max_length=120)
    phone_number: str = Field(pattern=r"^\+[1-9]\d{7,14}$")
    email: str = Field(
        max_length=254,
        pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
    )
    password: SecretStr
    confirm_password: SecretStr
    terms_accepted: bool
    privacy_accepted: bool
    remember_me: bool = False
    sms_notifications: bool = False
    preferred_language: Literal["en", "so"] = "en"

    @field_validator("full_name", "email", mode="before")
    @classmethod
    def strip_registration_text(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("phone_number", mode="before")
    @classmethod
    def normalize_registration_phone_number(cls, value: object) -> object:
        return normalize_public_phone_number(value) if isinstance(value, str) else value

    @field_validator("password", "confirm_password")
    @classmethod
    def validate_password_length(cls, value: SecretStr) -> SecretStr:
        password = value.get_secret_value()
        if len(password) < 8:
            raise ValueError("Password must be at least 8 characters")
        if len(password) > 128:
            raise ValueError("Password cannot exceed 128 characters")
        return value

    @model_validator(mode="after")
    def validate_password_confirmation(self) -> CustomerRegisterRequest:
        password = self.password.get_secret_value()
        if password != self.confirm_password.get_secret_value():
            raise ValueError("Passwords do not match")
        if is_common_password(password):
            raise ValueError("Choose a password that is not common or easily guessed")
        if not self.terms_accepted or not self.privacy_accepted:
            raise ValueError("Terms and Privacy Notice acceptance is required")
        return self


class CustomerLoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    identifier: str | None = Field(default=None, min_length=3, max_length=254)
    phone_number: str | None = Field(default=None, pattern=r"^\+[1-9]\d{7,14}$")
    password: SecretStr
    remember_me: bool = False

    @field_validator("identifier", mode="before")
    @classmethod
    def strip_login_identifier(cls, value: object) -> object:
        return value.strip() if isinstance(value, str) else value

    @field_validator("phone_number", mode="before")
    @classmethod
    def normalize_login_phone_number(cls, value: object) -> object:
        return normalize_public_phone_number(value) if isinstance(value, str) else value

    @field_validator("password")
    @classmethod
    def validate_password_length(cls, value: SecretStr) -> SecretStr:
        password = value.get_secret_value()
        if len(password) < 1:
            raise ValueError("Password is required")
        if len(password) > 128:
            raise ValueError("Password cannot exceed 128 characters")
        return value

    @model_validator(mode="after")
    def require_one_identifier(self) -> CustomerLoginRequest:
        if bool(self.identifier) == bool(self.phone_number):
            raise ValueError("Provide either an email address or phone number")
        return self


class CustomerAuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    profile: CustomerProfileResponse


class CustomerProfileResponse(BaseModel):
    full_name: str
    username: str
    phone_number: str | None
    email: str | None
    city_id: UUID | None
    city: str | None
    region: str | None
    phone_verified_at: datetime | None


class CustomerProfileUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    full_name: str | None = Field(default=None, min_length=2, max_length=120)
    city_id: UUID | None = None

    @model_validator(mode="after")
    def require_profile_change(self) -> CustomerProfileUpdate:
        if self.full_name is None and self.city_id is None:
            raise ValueError("Provide a profile field to update")
        return self


class CustomerSessionResponse(BaseModel):
    id: UUID
    created_at: datetime
    expires_at: datetime
    is_current: bool


class CustomerPasswordChange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    current_password: SecretStr
    new_password: SecretStr

    @field_validator("current_password", "new_password")
    @classmethod
    def validate_password_length(cls, value: SecretStr, info) -> SecretStr:
        password = value.get_secret_value()
        if info.field_name == "current_password" and len(password) < 1:
            raise ValueError("Current password is required")
        if info.field_name == "new_password" and len(password) < 8:
            raise ValueError("New password must be at least 8 characters")
        if len(password) > 128:
            raise ValueError("Password cannot exceed 128 characters")
        if info.field_name == "new_password" and is_common_password(password):
            raise ValueError("Choose a password that is not common or easily guessed")
        return value


class PublicProductSummary(BaseModel):
    id: UUID
    name: str
    product_code: str
    brand: str | None
    category: str
    manufacturer: str
    public_status: Literal["APPROVED", "SUSPENDED", "RECALLED"]
    importer: str | None
    country_of_origin: str | None
    qr_verification_available: bool
    image_url: str | None
    primary_image_url: str | None = None
    secondary_image_url: str | None = None
    official_mrp: Decimal | None
    currency: str | None
    official_prices: list[PublicOfficialPrice] = Field(default_factory=list)
    registered_at: datetime


class PublicProductBatch(BaseModel):
    batch_code: str
    manufacture_date: date | None
    expiry_date: date | None


class PublicProductRecall(BaseModel):
    reason: str
    recorded_at: datetime


class PublicProductDetail(PublicProductSummary):
    description: str | None
    batches: list[PublicProductBatch]
    recall_notices: list[PublicProductRecall] = Field(default_factory=list)


class PublicRecallNotice(BaseModel):
    product_name: str
    brand: str | None
    reason: str
    recorded_at: datetime


class PublicProductList(BaseModel):
    items: list[PublicProductSummary]
    page: int
    page_size: int
    total: int


class PublicLocation(BaseModel):
    id: UUID
    name: str
    region_id: UUID
    region: str


class PublicCatalogFilters(BaseModel):
    categories: list[str]
    brands: list[str]
    manufacturers: list[str]


class CustomerSavedProductResponse(BaseModel):
    saved_at: datetime
    product: PublicProductSummary


class CustomerDashboardResponse(BaseModel):
    profile: CustomerProfileResponse
    recent_scans: list[RecentScan]
    saved_products: list[CustomerSavedProductResponse]
    notifications: list[str]


class CustomerIssueReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    product_id: UUID | None = None
    report_type: str = Field(min_length=3, max_length=64, pattern=r"^[A-Z_]+$")
    description: str = Field(min_length=10, max_length=5000)


class CustomerIssueReportResponse(BaseModel):
    id: UUID
    status: str
    created_at: datetime
    report_type: str
    description: str
    product_name: str | None


class AdminCustomerReportItem(BaseModel):
    id: UUID
    product_name: str | None
    customer_name: str | None
    customer_phone: str | None
    report_type: str
    description: str
    status: Literal["OPEN", "IN_REVIEW", "RESOLVED", "DISMISSED"]
    created_at: datetime
    resolved_at: datetime | None


class AdminCustomerReportListResponse(BaseModel):
    items: list[AdminCustomerReportItem]
    page: int
    page_size: int
    total: int


class ProductPriceCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    product_id: UUID
    price_type: PriceType
    amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency: str = Field(min_length=3, max_length=3, pattern=r"^[A-Z]{3}$")
    effective_from: date
    effective_until: date | None = None

    @model_validator(mode="after")
    def validate_effective_dates(self) -> ProductPriceCreate:
        if self.effective_until is not None and self.effective_until <= self.effective_from:
            raise ValueError("The expiration date must follow the effective date")
        return self


class ProductPriceStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["ACTIVE", "INACTIVE"]


class ProductPriceItem(BaseModel):
    id: UUID
    product_id: UUID
    product_name: str
    product_code: str
    category_name: str
    price_type: PriceType
    amount: Decimal
    currency: str
    effective_from: datetime
    effective_until: datetime | None
    status: Literal["ACTIVE", "INACTIVE"]
    created_by_user_id: UUID | None
    updated_by_user_id: UUID | None
    created_at: datetime
    updated_at: datetime


class ProductPriceListResponse(BaseModel):
    items: list[ProductPriceItem]
    page: int
    page_size: int
    total: int


class ProductPriceOption(BaseModel):
    id: UUID
    name: str
    product_code: str
    category_id: UUID
    category_name: str
    approval_status: str


class CustomerPriceReportResponse(BaseModel):
    id: UUID
    product_id: UUID
    product_name: str
    seller_name: str
    city: str | None
    region: str | None
    official_price_snapshot: Decimal | None
    official_price_currency: str | None
    actual_price: Decimal
    currency: str
    description: str
    report_date: date
    status: PriceReportStatus
    investigation_outcome: str | None
    receipt_url: str | None
    created_at: datetime
    updated_at: datetime


class AdminPriceReportItem(CustomerPriceReportResponse):
    reporter_name: str | None
    reporter_phone: str | None
    assigned_to_user_id: UUID | None
    assigned_to_username: str | None
    last_note: str | None
    verified_at: datetime | None


class PriceReportListResponse(BaseModel):
    items: list[AdminPriceReportItem]
    page: int
    page_size: int
    total: int


class PriceReportUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    status: PriceReportStatus | None = None
    assigned_to_user_id: UUID | None = None
    investigation_note: str | None = Field(default=None, min_length=1, max_length=4000)
    investigation_outcome: str | None = Field(default=None, min_length=1, max_length=4000)

    @model_validator(mode="after")
    def require_an_update(self) -> PriceReportUpdate:
        if not self.model_fields_set:
            raise ValueError("Provide at least one report field to update")
        return self


class PriceReportHistoryItem(BaseModel):
    id: UUID
    event_type: str
    previous_status: PriceReportStatus | None
    new_status: PriceReportStatus | None
    assigned_to_username: str | None
    note: str | None
    investigation_outcome: str | None
    actor_username: str | None
    created_at: datetime


class GovernmentOfficer(BaseModel):
    id: UUID
    username: str


class AnalyticsGroup(BaseModel):
    name: str
    count: int


class PriceMonitoringAnalytics(BaseModel):
    products_with_active_prices: int
    price_changes_30_days: int
    customer_price_reports: int
    reports_awaiting_investigation: int
    verified_overpricing_cases: int
    reports_by_city: list[AnalyticsGroup]
    reports_by_category: list[AnalyticsGroup]
    reports_by_status: list[AnalyticsGroup]
    price_changes_by_day: list[AnalyticsGroup]
