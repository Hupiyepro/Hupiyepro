from __future__ import annotations

import re
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal
from typing import Annotated
from uuid import UUID

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    Response,
    UploadFile,
)
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased

from app.api.v1.auth import require_government_admin
from app.api.v1.customers import CustomerUser
from app.config import Settings, get_settings
from app.database import get_db
from app.models import (
    AuditLog,
    City,
    CustomerPriceReport,
    CustomerPriceReportHistory,
    CustomerProfile,
    Product,
    ProductCategory,
    ProductPrice,
    Region,
    Role,
    User,
)
from app.price_service import current_prices_by_product
from app.product_images import delete_media, read_media, store_price_report_receipt
from app.schemas import (
    AdminPriceReportItem,
    AnalyticsGroup,
    CustomerPriceReportResponse,
    GovernmentOfficer,
    PriceMonitoringAnalytics,
    PriceReportHistoryItem,
    PriceReportListResponse,
    PriceReportStatus,
    PriceReportUpdate,
    ProductPriceCreate,
    ProductPriceItem,
    ProductPriceListResponse,
    ProductPriceOption,
    ProductPriceStatusUpdate,
)

admin_router = APIRouter(prefix="/admin", tags=["government price monitoring"])
customer_router = APIRouter(prefix="/customer", tags=["customer price reporting"])
DbSession = Annotated[Session, Depends(get_db)]
GovernmentAdmin = Annotated[User, Depends(require_government_admin)]
AppSettings = Annotated[Settings, Depends(get_settings)]

REPORT_TRANSITIONS: dict[str, set[str]] = {
    "SUBMITTED": {"UNDER_REVIEW", "REJECTED"},
    "UNDER_REVIEW": {"INVESTIGATING", "REJECTED"},
    "INVESTIGATING": {"VERIFIED", "ACTION_REQUIRED", "RESOLVED", "REJECTED"},
    "VERIFIED": {"ACTION_REQUIRED", "RESOLVED"},
    "ACTION_REQUIRED": {"RESOLVED"},
    "RESOLVED": set(),
    "REJECTED": set(),
}
AWAITING_STATUSES = ("SUBMITTED", "UNDER_REVIEW", "INVESTIGATING")
CURRENCY_RE = re.compile(r"^[A-Z]{3}$")


def _not_found(resource: str) -> HTTPException:
    return HTTPException(status_code=404, detail=f"{resource} not found")


def _write_audit(
    db: Session,
    actor: User,
    request: Request,
    event_type: str,
    resource_type: str,
    resource_id: UUID,
    metadata: dict | None = None,
) -> None:
    db.add(
        AuditLog(
            actor_user_id=actor.id,
            event_type=event_type,
            resource_type=resource_type,
            resource_id=str(resource_id),
            event_metadata=metadata,
            ip_address=request.client.host if request.client else None,
        )
    )


def _price_item(
    price: ProductPrice,
    product_name: str,
    product_code: str,
    category_name: str,
) -> ProductPriceItem:
    return ProductPriceItem(
        id=price.id,
        product_id=price.product_id,
        product_name=product_name,
        product_code=product_code,
        category_name=category_name,
        price_type=price.price_type,
        amount=price.official_mrp,
        currency=price.currency,
        effective_from=price.effective_from,
        effective_until=price.effective_until,
        status=price.status,
        created_by_user_id=price.set_by_user_id,
        updated_by_user_id=price.updated_by_user_id,
        created_at=price.created_at,
        updated_at=price.updated_at,
    )


def _as_utc_midnight(value: date | None) -> datetime | None:
    return datetime.combine(value, time.min, tzinfo=UTC) if value is not None else None


def _receipt_response_url(report_id: UUID, *, admin: bool) -> str:
    prefix = "admin" if admin else "customer"
    return f"/api/v1/{prefix}/price-reports/{report_id}/receipt"


def _customer_report_response(
    report: CustomerPriceReport,
    product_name: str,
    city_name: str | None,
    region_name: str | None,
    *,
    admin: bool = False,
) -> CustomerPriceReportResponse:
    return CustomerPriceReportResponse(
        id=report.id,
        product_id=report.product_id,
        product_name=product_name,
        seller_name=report.seller_name,
        city=city_name,
        region=region_name,
        official_price_snapshot=report.official_price_snapshot,
        official_price_currency=report.official_price_currency,
        actual_price=report.actual_price,
        currency=report.currency,
        description=report.description,
        report_date=report.report_date,
        status=report.status,
        investigation_outcome=report.investigation_outcome if admin else None,
        receipt_url=(
            _receipt_response_url(report.id, admin=admin)
            if report.receipt_image_path
            else None
        ),
        created_at=report.created_at,
        updated_at=report.updated_at,
    )


def _receipt_file(report: CustomerPriceReport, settings: Settings) -> Response:
    if not report.receipt_image_path:
        raise _not_found("Receipt image")
    stored_image = read_media(report.receipt_image_path, settings)
    if stored_image is None:
        raise _not_found("Receipt image")
    return Response(
        stored_image.content,
        media_type=stored_image.content_type,
        headers={"Cache-Control": "private, no-store"},
    )


def _validate_actual_price(value: Decimal) -> Decimal:
    if not value.is_finite() or value <= 0 or value >= Decimal(10000000000):
        raise HTTPException(status_code=422, detail="Actual price must be greater than zero")
    if value.quantize(Decimal("0.01")) != value:
        raise HTTPException(status_code=422, detail="Actual price supports at most two decimals")
    return value


def _validate_currency(value: str) -> str:
    currency = value.strip().upper()
    if not CURRENCY_RE.fullmatch(currency):
        raise HTTPException(status_code=422, detail="Currency must be a three-letter ISO code")
    return currency


@admin_router.get("/price-products", response_model=list[ProductPriceOption])
def list_price_products(
    db: DbSession,
    _: GovernmentAdmin,
) -> list[ProductPriceOption]:
    products = db.execute(
        select(
            Product.id,
            Product.name,
            Product.product_code,
            Product.approval_status,
            Product.category_id,
            ProductCategory.name,
        )
        .join(ProductCategory, ProductCategory.id == Product.category_id)
        .where(Product.is_active.is_(True))
        .order_by(Product.created_at.desc(), Product.id.desc())
    )
    return [
        ProductPriceOption(
            id=product_id,
            name=name,
            product_code=product_code,
            category_id=category_id,
            category_name=category_name,
            approval_status=approval_status,
        )
        for product_id, name, product_code, approval_status, category_id, category_name in products
    ]


@admin_router.get("/prices", response_model=ProductPriceListResponse)
def list_prices(
    db: DbSession,
    _: GovernmentAdmin,
    product_id: UUID | None = None,
    category_id: UUID | None = None,
    search: str | None = Query(default=None, max_length=180),
    price_type: str | None = Query(default=None, pattern=r"^(MAXIMUM_RETAIL|WHOLESALE|APPROVED_SELLING)$"),
    price_status: str | None = Query(default=None, alias="status", pattern=r"^(ACTIVE|INACTIVE)$"),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
) -> ProductPriceListResponse:
    filters = []
    if product_id is not None:
        filters.append(ProductPrice.product_id == product_id)
    if category_id is not None:
        filters.append(Product.category_id == category_id)
    if search and search.strip():
        term = f"%{search.strip()}%"
        filters.append(
            or_(
                Product.name.ilike(term),
                Product.product_code.ilike(term),
                ProductCategory.name.ilike(term),
            )
        )
    if price_type is not None:
        filters.append(ProductPrice.price_type == price_type)
    if price_status is not None:
        filters.append(ProductPrice.status == price_status)
    total = db.scalar(
        select(func.count())
        .select_from(ProductPrice)
        .join(Product, Product.id == ProductPrice.product_id)
        .join(ProductCategory, ProductCategory.id == Product.category_id)
        .where(*filters)
    ) or 0
    rows = db.execute(
        select(ProductPrice, Product.name, Product.product_code, ProductCategory.name)
        .join(Product, Product.id == ProductPrice.product_id)
        .join(ProductCategory, ProductCategory.id == Product.category_id)
        .where(*filters)
        .order_by(ProductPrice.created_at.desc(), ProductPrice.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return ProductPriceListResponse(
        items=[_price_item(price, name, code, category) for price, name, code, category in rows],
        page=page,
        page_size=page_size,
        total=total,
    )


@admin_router.post("/prices", response_model=ProductPriceItem, status_code=201)
def create_price(
    payload: ProductPriceCreate,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
) -> ProductPriceItem:
    product = db.scalar(
        select(Product).where(Product.id == payload.product_id, Product.is_active.is_(True))
    )
    if product is None:
        raise _not_found("Active product")

    start = _as_utc_midnight(payload.effective_from)
    end = _as_utc_midnight(payload.effective_until)
    if start is None:
        raise HTTPException(status_code=422, detail="An effective date is required")
    future_price = db.scalar(
        select(ProductPrice)
        .where(
            ProductPrice.product_id == product.id,
            ProductPrice.price_type == payload.price_type,
            ProductPrice.status == "ACTIVE",
            ProductPrice.effective_from > start,
        )
        .limit(1)
    )
    if future_price is not None:
        raise HTTPException(
            status_code=409,
            detail="A future price of this type already starts after that date",
        )
    same_day_prices = db.scalars(
        select(ProductPrice)
        .where(
            ProductPrice.product_id == product.id,
            ProductPrice.price_type == payload.price_type,
            ProductPrice.status == "ACTIVE",
            ProductPrice.effective_from == start,
        )
        .with_for_update()
    ).all()
    now = datetime.now(UTC)
    for same_day_price in same_day_prices:
        same_day_price.status = "INACTIVE"
        same_day_price.updated_by_user_id = actor.id
        same_day_price.updated_at = now
    previous_prices = db.scalars(
        select(ProductPrice)
        .where(
            ProductPrice.product_id == product.id,
            ProductPrice.price_type == payload.price_type,
            ProductPrice.status == "ACTIVE",
            ProductPrice.effective_from < start,
            or_(ProductPrice.effective_until.is_(None), ProductPrice.effective_until > start),
        )
        .with_for_update()
    ).all()
    for previous in previous_prices:
        previous.effective_until = start
        previous.updated_by_user_id = actor.id
        previous.updated_at = now

    price = ProductPrice(
        product_id=product.id,
        official_mrp=payload.amount,
        currency=payload.currency,
        price_type=payload.price_type,
        status="ACTIVE",
        effective_from=start,
        effective_until=end,
        set_by_user_id=actor.id,
        updated_by_user_id=actor.id,
    )
    db.add(price)
    db.flush()
    _write_audit(
        db,
        actor,
        request,
        "government.price.created",
        "product_price",
        price.id,
        {"price_type": price.price_type, "currency": price.currency},
    )
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise HTTPException(status_code=409, detail="The price could not be recorded") from error
    db.refresh(price)
    category_name = db.scalar(
        select(ProductCategory.name).where(ProductCategory.id == product.category_id)
    )
    return _price_item(price, product.name, product.product_code, category_name)


@admin_router.patch("/prices/{price_id}", response_model=ProductPriceItem)
def change_price_status(
    price_id: UUID,
    payload: ProductPriceStatusUpdate,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
) -> ProductPriceItem:
    price = db.scalar(
        select(ProductPrice).where(ProductPrice.id == price_id).with_for_update()
    )
    if price is None:
        raise _not_found("Price")
    if payload.status == "ACTIVE" and price.status != "ACTIVE":
        end = price.effective_until or datetime.max.replace(tzinfo=UTC)
        overlap = db.scalar(
            select(ProductPrice.id)
            .where(
                ProductPrice.id != price.id,
                ProductPrice.product_id == price.product_id,
                ProductPrice.price_type == price.price_type,
                ProductPrice.status == "ACTIVE",
                ProductPrice.effective_from < end,
                or_(
                    ProductPrice.effective_until.is_(None),
                    ProductPrice.effective_until > price.effective_from,
                ),
            )
            .limit(1)
        )
        if overlap is not None:
            raise HTTPException(
                status_code=409,
                detail="Another active price overlaps this effective period",
            )
    old_status = price.status
    price.status = payload.status
    price.updated_by_user_id = actor.id
    price.updated_at = datetime.now(UTC)
    _write_audit(
        db,
        actor,
        request,
        "government.price.status_changed",
        "product_price",
        price.id,
        {"from": old_status, "to": price.status},
    )
    db.commit()
    db.refresh(price)
    product = db.get(Product, price.product_id)
    if product is None:
        raise _not_found("Product")
    category_name = db.scalar(
        select(ProductCategory.name).where(ProductCategory.id == product.category_id)
    )
    return _price_item(price, product.name, product.product_code, category_name)


@customer_router.post(
    "/price-reports",
    response_model=CustomerPriceReportResponse,
    status_code=201,
)
async def create_customer_price_report(
    request: Request,
    db: DbSession,
    user: CustomerUser,
    settings: AppSettings,
    product_id: Annotated[UUID, Form()],
    seller_name: Annotated[str, Form()],
    actual_price: Annotated[Decimal, Form()],
    currency: Annotated[str, Form()],
    description: Annotated[str, Form()],
    report_date: Annotated[date, Form()],
    city_id: Annotated[UUID | None, Form()] = None,
    region_id: Annotated[UUID | None, Form()] = None,
    receipt: Annotated[UploadFile | None, File()] = None,
) -> CustomerPriceReportResponse:
    seller = seller_name.strip()
    details = description.strip()
    if not 2 <= len(seller) <= 180:
        raise HTTPException(status_code=422, detail="Seller name must be between 2 and 180 characters")
    if not 10 <= len(details) <= 5000:
        raise HTTPException(status_code=422, detail="Description must be between 10 and 5000 characters")
    if city_id is None and region_id is None:
        raise HTTPException(status_code=422, detail="Choose a city or region for the report")
    if report_date > datetime.now(UTC).date():
        raise HTTPException(status_code=422, detail="Report date cannot be in the future")
    paid = _validate_actual_price(actual_price)
    reported_currency = _validate_currency(currency)

    product = db.scalar(
        select(Product)
        .where(
            Product.id == product_id,
            Product.approval_status == "APPROVED",
            Product.is_active.is_(True),
        )
    )
    if product is None:
        raise _not_found("Published product")

    city = db.get(City, city_id) if city_id else None
    region = db.get(Region, region_id) if region_id else None
    if city_id and city is None:
        raise _not_found("City")
    if region_id and region is None:
        raise _not_found("Region")
    if city is not None:
        if region is not None and city.region_id != region.id:
            raise HTTPException(status_code=422, detail="The city does not belong to that region")
        region = db.get(Region, city.region_id)

    current_prices = current_prices_by_product(db, [product.id]).get(product.id, [])
    official_price = next(
        (price for price in current_prices if price.price_type == "MAXIMUM_RETAIL"),
        None,
    )
    if official_price is None:
        raise HTTPException(
            status_code=422,
            detail="No official maximum retail price is currently published for this product",
        )

    receipt_path = await store_price_report_receipt(receipt, settings) if receipt else None
    report = CustomerPriceReport(
        product_id=product.id,
        reporter_user_id=user.id,
        city_id=city.id if city else None,
        region_id=region.id if region else None,
        seller_name=seller,
        official_price_snapshot=official_price.official_mrp,
        official_price_currency=official_price.currency,
        actual_price=paid,
        currency=reported_currency,
        description=details,
        receipt_image_path=receipt_path,
        report_date=report_date,
        status="SUBMITTED",
    )
    db.add(report)
    try:
        db.flush()
        db.add(
            CustomerPriceReportHistory(
                report_id=report.id,
                actor_user_id=user.id,
                event_type="SUBMITTED",
                new_status="SUBMITTED",
                note="Customer submitted an overpricing report",
                created_at=datetime.now(UTC),
            )
        )
        _write_audit(
            db,
            user,
            request,
            "customer.price_report.created",
            "customer_price_report",
            report.id,
            {"product_id": str(product.id), "receipt_attached": receipt_path is not None},
        )
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if receipt_path:
            delete_media(receipt_path, settings)
        raise HTTPException(status_code=409, detail="The price report could not be saved") from error
    except Exception:
        db.rollback()
        if receipt_path:
            delete_media(receipt_path, settings)
        raise
    db.refresh(report)
    return _customer_report_response(
        report,
        product.name,
        city.name if city else None,
        region.name if region else None,
    )


@customer_router.get("/price-reports", response_model=list[CustomerPriceReportResponse])
def list_customer_price_reports(
    db: DbSession,
    user: CustomerUser,
) -> list[CustomerPriceReportResponse]:
    rows = db.execute(
        select(CustomerPriceReport, Product.name, City.name, Region.name)
        .join(Product, Product.id == CustomerPriceReport.product_id)
        .outerjoin(City, City.id == CustomerPriceReport.city_id)
        .outerjoin(Region, Region.id == CustomerPriceReport.region_id)
        .where(CustomerPriceReport.reporter_user_id == user.id)
        .order_by(CustomerPriceReport.created_at.desc(), CustomerPriceReport.id)
    )
    return [
        _customer_report_response(report, product, city, region)
        for report, product, city, region in rows
    ]


@customer_router.get("/price-reports/{report_id}/receipt")
def download_customer_price_report_receipt(
    report_id: UUID,
    db: DbSession,
    user: CustomerUser,
    settings: AppSettings,
) -> Response:
    report = db.scalar(
        select(CustomerPriceReport).where(
            CustomerPriceReport.id == report_id,
            CustomerPriceReport.reporter_user_id == user.id,
        )
    )
    if report is None:
        raise _not_found("Price report")
    return _receipt_file(report, settings)


@admin_router.get("/price-reports", response_model=PriceReportListResponse)
def list_price_reports(
    db: DbSession,
    _: GovernmentAdmin,
    status_filter: Annotated[PriceReportStatus | None, Query(alias="status")] = None,
    city_id: UUID | None = None,
    product_id: UUID | None = None,
    search: str | None = Query(default=None, max_length=180),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=100),
) -> PriceReportListResponse:
    filters = []
    if status_filter:
        filters.append(CustomerPriceReport.status == status_filter)
    if city_id:
        filters.append(CustomerPriceReport.city_id == city_id)
    if product_id:
        filters.append(CustomerPriceReport.product_id == product_id)
    if search and search.strip():
        term = f"%{search.strip()}%"
        product_matches = (
            select(Product.id)
            .join(ProductCategory, ProductCategory.id == Product.category_id)
            .where(
                or_(
                    Product.name.ilike(term),
                    Product.product_code.ilike(term),
                    ProductCategory.name.ilike(term),
                )
            )
        )
        customer_matches = select(CustomerProfile.user_id).where(
            or_(
                CustomerProfile.display_name.ilike(term),
                CustomerProfile.phone_number.ilike(term),
            )
        )
        username_matches = select(User.id).where(User.username.ilike(term))
        filters.append(
            or_(
                CustomerPriceReport.seller_name.ilike(term),
                CustomerPriceReport.description.ilike(term),
                CustomerPriceReport.product_id.in_(product_matches),
                CustomerPriceReport.reporter_user_id.in_(customer_matches),
                CustomerPriceReport.reporter_user_id.in_(username_matches),
            )
        )
    total = db.scalar(
        select(func.count()).select_from(CustomerPriceReport).where(*filters)
    ) or 0

    reporter = aliased(User)
    officer = aliased(User)
    profile = aliased(CustomerProfile)
    latest_note = (
        select(CustomerPriceReportHistory.note)
        .where(
            CustomerPriceReportHistory.report_id == CustomerPriceReport.id,
            CustomerPriceReportHistory.note.is_not(None),
        )
        .order_by(CustomerPriceReportHistory.created_at.desc())
        .limit(1)
        .scalar_subquery()
    )
    rows = db.execute(
        select(
            CustomerPriceReport,
            Product.name,
            City.name,
            Region.name,
            profile.display_name,
            profile.phone_number,
            officer.id,
            officer.username,
            latest_note,
        )
        .join(Product, Product.id == CustomerPriceReport.product_id)
        .outerjoin(City, City.id == CustomerPriceReport.city_id)
        .outerjoin(Region, Region.id == CustomerPriceReport.region_id)
        .outerjoin(reporter, reporter.id == CustomerPriceReport.reporter_user_id)
        .outerjoin(profile, profile.user_id == reporter.id)
        .outerjoin(officer, officer.id == CustomerPriceReport.assigned_to_user_id)
        .where(*filters)
        .order_by(CustomerPriceReport.created_at.desc(), CustomerPriceReport.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = []
    for report, product, city, region, reporter_name, phone, officer_id, officer_name, note in rows:
        customer = _customer_report_response(report, product, city, region, admin=True)
        items.append(
            AdminPriceReportItem(
                **customer.model_dump(),
                reporter_name=reporter_name,
                reporter_phone=phone,
                assigned_to_user_id=officer_id,
                assigned_to_username=officer_name,
                last_note=note,
                verified_at=report.verified_at,
            )
        )
    return PriceReportListResponse(items=items, page=page, page_size=page_size, total=total)


@admin_router.get("/officers", response_model=list[GovernmentOfficer])
def list_government_officers(
    db: DbSession,
    _: GovernmentAdmin,
) -> list[GovernmentOfficer]:
    officers = db.scalars(
        select(User)
        .join(User.roles)
        .where(
            Role.scope == "GOVERNMENT",
            Role.is_active.is_(True),
            User.is_active.is_(True),
        )
        .order_by(User.created_at.desc(), User.id.desc())
        .distinct()
    )
    return [GovernmentOfficer(id=officer.id, username=officer.username) for officer in officers]


@admin_router.get(
    "/price-reports/{report_id}/history",
    response_model=list[PriceReportHistoryItem],
)
def list_price_report_history(
    report_id: UUID,
    db: DbSession,
    _: GovernmentAdmin,
) -> list[PriceReportHistoryItem]:
    if db.get(CustomerPriceReport, report_id) is None:
        raise _not_found("Price report")
    actor = aliased(User)
    assigned = aliased(User)
    rows = db.execute(
        select(CustomerPriceReportHistory, actor.username, assigned.username)
        .outerjoin(actor, actor.id == CustomerPriceReportHistory.actor_user_id)
        .outerjoin(assigned, assigned.id == CustomerPriceReportHistory.assigned_to_user_id)
        .where(CustomerPriceReportHistory.report_id == report_id)
        .order_by(CustomerPriceReportHistory.created_at, CustomerPriceReportHistory.id)
    )
    return [
        PriceReportHistoryItem(
            id=entry.id,
            event_type=entry.event_type,
            previous_status=entry.previous_status,
            new_status=entry.new_status,
            assigned_to_username=assigned_name,
            note=entry.note,
            investigation_outcome=entry.investigation_outcome,
            actor_username=actor_name,
            created_at=entry.created_at,
        )
        for entry, actor_name, assigned_name in rows
    ]


@admin_router.patch("/price-reports/{report_id}", response_model=AdminPriceReportItem)
def update_price_report(
    report_id: UUID,
    payload: PriceReportUpdate,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
) -> AdminPriceReportItem:
    report = db.scalar(
        select(CustomerPriceReport)
        .where(CustomerPriceReport.id == report_id)
        .with_for_update()
    )
    if report is None:
        raise _not_found("Price report")
    values = payload.model_dump(exclude_unset=True)
    old_status = report.status
    next_status = values.get("status", old_status)
    if next_status != old_status and next_status not in REPORT_TRANSITIONS[old_status]:
        raise HTTPException(
            status_code=409,
            detail=f"Report status cannot change from {old_status} to {next_status}",
        )
    if next_status == "VERIFIED" and not (
        values.get("investigation_outcome") or report.investigation_outcome
    ):
        raise HTTPException(
            status_code=422,
            detail="Record an investigation outcome before verifying the overpricing report",
        )

    next_assignee = values.get("assigned_to_user_id", report.assigned_to_user_id)
    if next_assignee is not None:
        assignee = db.scalar(
            select(User)
            .join(User.roles)
            .where(
                User.id == next_assignee,
                User.is_active.is_(True),
                Role.scope == "GOVERNMENT",
                Role.is_active.is_(True),
            )
        )
        if assignee is None:
            raise HTTPException(status_code=422, detail="Assigned officer must be an active government admin")
    previous_assignee = report.assigned_to_user_id
    if "assigned_to_user_id" in values:
        report.assigned_to_user_id = next_assignee
    if "status" in values:
        report.status = next_status
    if "investigation_outcome" in values:
        report.investigation_outcome = values["investigation_outcome"]
    if report.status == "VERIFIED" and report.verified_at is None:
        report.verified_at = datetime.now(UTC)
    now = datetime.now(UTC)
    report.updated_at = now

    status_changed = old_status != report.status
    assignee_changed = previous_assignee != report.assigned_to_user_id
    has_note = "investigation_note" in values or "investigation_outcome" in values
    if status_changed or assignee_changed or has_note:
        if status_changed:
            event_type = "STATUS_CHANGED"
        elif assignee_changed:
            event_type = "ASSIGNED"
        else:
            event_type = "NOTE_ADDED"
        db.add(
            CustomerPriceReportHistory(
                report_id=report.id,
                actor_user_id=actor.id,
                event_type=event_type,
                previous_status=old_status if status_changed else None,
                new_status=report.status if status_changed else None,
                assigned_to_user_id=report.assigned_to_user_id,
                note=values.get("investigation_note"),
                investigation_outcome=report.investigation_outcome,
                created_at=now,
            )
        )
        _write_audit(
            db,
            actor,
            request,
            "government.price_report.updated",
            "customer_price_report",
            report.id,
            {
                "status": report.status,
                "assigned_to_user_id": (
                    str(report.assigned_to_user_id) if report.assigned_to_user_id else None
                ),
            },
        )
    db.commit()
    db.refresh(report)
    return _admin_report_item(db, report)


def _admin_report_item(db: Session, report: CustomerPriceReport) -> AdminPriceReportItem:
    reporter = aliased(User)
    profile = aliased(CustomerProfile)
    assigned = aliased(User)
    latest_note = (
        select(CustomerPriceReportHistory.note)
        .where(
            CustomerPriceReportHistory.report_id == report.id,
            CustomerPriceReportHistory.note.is_not(None),
        )
        .order_by(CustomerPriceReportHistory.created_at.desc())
        .limit(1)
        .scalar_subquery()
    )
    row = db.execute(
        select(
            Product.name,
            City.name,
            Region.name,
            profile.display_name,
            profile.phone_number,
            assigned.id,
            assigned.username,
            latest_note,
        )
        .select_from(CustomerPriceReport)
        .join(Product, Product.id == CustomerPriceReport.product_id)
        .outerjoin(City, City.id == CustomerPriceReport.city_id)
        .outerjoin(Region, Region.id == CustomerPriceReport.region_id)
        .outerjoin(reporter, reporter.id == CustomerPriceReport.reporter_user_id)
        .outerjoin(profile, profile.user_id == reporter.id)
        .outerjoin(assigned, assigned.id == CustomerPriceReport.assigned_to_user_id)
        .where(CustomerPriceReport.id == report.id)
    ).one()
    product, city, region, reporter_name, phone, officer_id, officer_name, note = row
    customer = _customer_report_response(report, product, city, region, admin=True)
    return AdminPriceReportItem(
        **customer.model_dump(),
        reporter_name=reporter_name,
        reporter_phone=phone,
        assigned_to_user_id=officer_id,
        assigned_to_username=officer_name,
        last_note=note,
        verified_at=report.verified_at,
    )


@admin_router.get("/price-reports/{report_id}/receipt")
def download_admin_price_report_receipt(
    report_id: UUID,
    db: DbSession,
    _: GovernmentAdmin,
    settings: AppSettings,
) -> Response:
    report = db.get(CustomerPriceReport, report_id)
    if report is None:
        raise _not_found("Price report")
    return _receipt_file(report, settings)


@admin_router.get("/price-analytics", response_model=PriceMonitoringAnalytics)
def get_price_monitoring_analytics(
    db: DbSession,
    _: GovernmentAdmin,
) -> PriceMonitoringAnalytics:
    now = datetime.now(UTC)
    since = now - timedelta(days=30)
    current_price_filters = (
        ProductPrice.status == "ACTIVE",
        ProductPrice.effective_from <= now,
        or_(ProductPrice.effective_until.is_(None), ProductPrice.effective_until > now),
    )
    products_with_active_prices = db.scalar(
        select(func.count(func.distinct(ProductPrice.product_id))).where(*current_price_filters)
    ) or 0
    price_changes = db.scalar(
        select(func.count())
        .select_from(ProductPrice)
        .where(ProductPrice.created_at >= since)
    ) or 0
    report_count = db.scalar(select(func.count()).select_from(CustomerPriceReport)) or 0
    awaiting_count = db.scalar(
        select(func.count())
        .select_from(CustomerPriceReport)
        .where(CustomerPriceReport.status.in_(AWAITING_STATUSES))
    ) or 0
    verified_count = db.scalar(
        select(func.count())
        .select_from(CustomerPriceReport)
        .where(CustomerPriceReport.verified_at.is_not(None))
    ) or 0

    report_location = func.coalesce(City.name, Region.name, "Unspecified")
    reports_by_city = [
        AnalyticsGroup(name=name or "Unspecified", count=count)
        for name, count in db.execute(
            select(report_location, func.count())
            .select_from(CustomerPriceReport)
            .outerjoin(City, City.id == CustomerPriceReport.city_id)
            .outerjoin(Region, Region.id == CustomerPriceReport.region_id)
            .group_by(report_location)
            .order_by(func.count().desc(), report_location)
        )
    ]
    reports_by_category = [
        AnalyticsGroup(name=name, count=count)
        for name, count in db.execute(
            select(ProductCategory.name, func.count())
            .select_from(CustomerPriceReport)
            .join(Product, Product.id == CustomerPriceReport.product_id)
            .join(ProductCategory, ProductCategory.id == Product.category_id)
            .group_by(ProductCategory.name)
            .order_by(func.count().desc(), ProductCategory.name)
        )
    ]
    reports_by_status = [
        AnalyticsGroup(name=status, count=count)
        for status, count in db.execute(
            select(CustomerPriceReport.status, func.count())
            .group_by(CustomerPriceReport.status)
            .order_by(CustomerPriceReport.status)
        )
    ]
    price_changes_by_day = [
        AnalyticsGroup(
            name=day.isoformat() if hasattr(day, "isoformat") else str(day),
            count=count,
        )
        for day, count in db.execute(
            select(func.date(ProductPrice.created_at), func.count())
            .where(ProductPrice.created_at >= since)
            .group_by(func.date(ProductPrice.created_at))
            .order_by(func.date(ProductPrice.created_at))
        )
    ]
    return PriceMonitoringAnalytics(
        products_with_active_prices=products_with_active_prices,
        price_changes_30_days=price_changes,
        customer_price_reports=report_count,
        reports_awaiting_investigation=awaiting_count,
        verified_overpricing_cases=verified_count,
        reports_by_city=reports_by_city,
        reports_by_category=reports_by_category,
        reports_by_status=reports_by_status,
        price_changes_by_day=price_changes_by_day,
    )
