from __future__ import annotations

import logging
from datetime import UTC, date, datetime, time, timedelta
from io import BytesIO
from typing import Annotated
from uuid import UUID, uuid4
from zoneinfo import ZoneInfo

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
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from sqlalchemy import func, or_, select, text, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.api.v1.auth import add_auth_audit, require_government_admin
from app.config import Settings, get_settings
from app.database import get_db
from app.models import (
    AuditLog,
    City,
    CustomerProfile,
    Importer,
    Manufacturer,
    Product,
    ProductApprovalHistory,
    ProductBatch,
    ProductCategory,
    ProductPrice,
    ProductQrCode,
    ProductScan,
    ProductSerial,
    QualityInspection,
    Region,
    RegistrationBatch,
    User,
)
from app.product_images import (
    delete_media,
    delete_product_image,
    delete_product_image_if_unreferenced,
    read_media,
    read_product_image,
    store_product_image,
)
from app.qr_codes import (
    create_label_sheet,
    create_product_qr_print_pdf,
    create_verification_token,
    hash_verification_token,
    save_qr_image,
)
from app.registration_batch_status import synchronize_registration_batch_status
from app.schemas import (
    BatchListItem,
    CategoryCreate,
    CategoryResponse,
    OrganizationCreate,
    OrganizationResponse,
    OrganizationUpdate,
    ProductApprovalEvent,
    ProductApprovalRequest,
    ProductBatchCreate,
    ProductBatchResponse,
    ProductBatchUpdate,
    ProductCitiesResponse,
    ProductCitiesUpdate,
    ProductCityResponse,
    ProductCreate,
    ProductDetail,
    ProductInspectionDetail,
    ProductListItem,
    ProductListResponse,
    ProductPriceDetail,
    ProductQrListItem,
    ProductReference,
    ProductSerialResponse,
    ProductUpdate,
    QRRevocationRequest,
)
from app.sms_service import SmsError, send_sms

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/admin", tags=["government product management"])
DbSession = Annotated[Session, Depends(get_db)]
GovernmentAdmin = Annotated[User, Depends(require_government_admin)]
AppSettings = Annotated[Settings, Depends(get_settings)]
APPROVAL_TRANSITIONS = {
    "SUBMIT": {"DRAFT": "PENDING_REVIEW", "REJECTED": "PENDING_REVIEW"},
    "APPROVE": {"PENDING_REVIEW": "APPROVED"},
    "REJECT": {"PENDING_REVIEW": "REJECTED"},
    "SUSPEND": {"APPROVED": "SUSPENDED"},
    "RECALL": {"APPROVED": "RECALLED", "SUSPENDED": "RECALLED"},
    "PUBLISH": {"APPROVED": "APPROVED"},
}


def not_found(resource: str) -> HTTPException:
    return HTTPException(status_code=404, detail=f"{resource} not found")


def write_audit(
    db: Session,
    actor: User,
    event_type: str,
    request: Request,
    resource_id: UUID | None = None,
    metadata: dict | None = None,
) -> None:
    db.add(
        AuditLog(
            actor_user_id=actor.id,
            event_type=event_type,
            resource_type="product" if resource_id else None,
            resource_id=str(resource_id) if resource_id else None,
            event_metadata=metadata,
            ip_address=request.client.host if request.client else None,
        )
    )


def lock_registration_batch_for_product(db: Session, product_id: UUID) -> UUID | None:
    batch_id = db.scalar(
        select(Product.registration_batch_id).where(Product.id == product_id)
    )
    if batch_id is not None:
        db.scalar(
            select(RegistrationBatch.id)
            .where(RegistrationBatch.id == batch_id)
            .with_for_update()
        )
    return batch_id


def product_query():
    return (
        select(Product)
        .options(
            joinedload(Product.category),
            joinedload(Product.manufacturer),
            joinedload(Product.importer),
            joinedload(Product.qr_code),
            selectinload(Product.batches).selectinload(ProductBatch.serials),
        )
    )


def product_list_item(product: Product) -> ProductListItem:
    latest_batch = max(product.batches, key=lambda batch: batch.created_at, default=None)
    qr_code = product.qr_code
    return ProductListItem(
        id=product.id,
        product_code=product.product_code,
        serial_number=product.serial_number,
        name=product.name,
        brand=product.brand,
        category=ProductReference(id=product.category.id, name=product.category.name),
        manufacturer=ProductReference(id=product.manufacturer.id, name=product.manufacturer.name),
        importer=(
            ProductReference(id=product.importer.id, name=product.importer.name)
            if product.importer
            else None
        ),
        country_of_origin=product.country_of_origin,
        approval_status=product.approval_status,
        is_active=product.is_active,
        has_image=bool(
            product.image_path or product.primary_image_url or product.secondary_image_url
        ),
        image_url=(
            f"/api/v1/admin/products/{product.id}/image" if product.image_path else None
        ),
        primary_image_url=product.primary_image_url,
        secondary_image_url=product.secondary_image_url,
        batch_count=len(product.batches),
        latest_batch_code=latest_batch.batch_code if latest_batch else None,
        qr_generated=qr_code is not None,
        qr_active=bool(qr_code and qr_code.qr_active),
        qr_revoked_at=qr_code.qr_revoked_at if qr_code else None,
        qr_revocation_reason=qr_code.qr_revocation_reason if qr_code else None,
        qr_download_url=(
            f"/api/v1/admin/products/{product.id}/qr.png"
            if qr_code and qr_code.qr_active
            else None
        ),
        qr_created_at=qr_code.created_at if qr_code else None,
        created_at=product.created_at,
    )


def product_detail(db: Session, product: Product) -> ProductDetail:
    approval_rows = db.execute(
        select(ProductApprovalHistory, User.username)
        .outerjoin(User, User.id == ProductApprovalHistory.actor_user_id)
        .where(ProductApprovalHistory.product_id == product.id)
        .order_by(ProductApprovalHistory.created_at.desc())
    )
    history = [
        ProductApprovalEvent(
            id=event.id,
            actor_username=username,
            action=event.action,
            previous_status=event.previous_status,
            new_status=event.new_status,
            note=event.note,
            created_at=event.created_at,
        )
        for event, username in approval_rows
    ]
    batches = [
        ProductBatchResponse(
            id=batch.id,
            batch_code=batch.batch_code,
            manufacture_date=batch.manufacture_date,
            expiry_date=batch.expiry_date,
            quantity=batch.quantity,
            quality_status=batch.quality_status,
            inspection_status=batch.inspection_status,
            serials=[
                ProductSerialResponse(
                    id=serial.id,
                    serial_number=serial.serial_number,
                    qr_active=serial.qr_active,
                    qr_revoked_at=serial.qr_revoked_at,
                    qr_revocation_reason=serial.qr_revocation_reason,
                    qr_download_url=(
                        f"/api/v1/admin/serials/{serial.id}/qr.png" if serial.qr_active else None
                    ),
                )
                for serial in batch.serials
            ],
        )
        for batch in product.batches
    ]
    prices = db.scalars(
        select(ProductPrice)
        .where(ProductPrice.product_id == product.id)
        .order_by(ProductPrice.effective_from.desc(), ProductPrice.created_at.desc())
    ).all()
    inspection_rows = db.execute(
        select(QualityInspection, ProductBatch.batch_code)
        .outerjoin(ProductBatch, ProductBatch.id == QualityInspection.batch_id)
        .where(QualityInspection.product_id == product.id)
        .order_by(QualityInspection.inspected_at.desc())
    )
    return ProductDetail(
        **product_list_item(product).model_dump(),
        description=product.description,
        quality_information=product.quality_information,
        product_quality=product.product_quality,
        net_weight=product.net_weight,
        packaging_information=product.packaging_information,
        updated_at=product.updated_at,
        batches=batches,
        approval_history=history,
        prices=[
            ProductPriceDetail(
                price_type=price.price_type,
                official_mrp=price.official_mrp,
                currency=price.currency,
                effective_from=price.effective_from,
                effective_until=price.effective_until,
                status=price.status,
            )
            for price in prices
        ],
        inspections=[
            ProductInspectionDetail(
                id=inspection.id,
                batch_code=batch_code,
                result=inspection.result,
                notes=inspection.notes,
                inspected_at=inspection.inspected_at,
            )
            for inspection, batch_code in inspection_rows
        ],
    )


def get_active_category(db: Session, category_id: UUID) -> ProductCategory:
    category = db.get(ProductCategory, category_id)
    if category is None or not category.is_active:
        raise HTTPException(status_code=422, detail="Choose an active product category")
    return category


def get_manufacturer(db: Session, manufacturer_id: UUID) -> Manufacturer:
    manufacturer = db.get(Manufacturer, manufacturer_id)
    if manufacturer is None or not manufacturer.is_active:
        raise HTTPException(status_code=422, detail="Choose an active manufacturer")
    return manufacturer


def get_importer(db: Session, importer_id: UUID | None) -> Importer | None:
    if importer_id is None:
        return None
    importer = db.get(Importer, importer_id)
    if importer is None or not importer.is_active:
        raise HTTPException(status_code=422, detail="Choose an active importer")
    return importer


def next_product_sequence_value(db: Session, sequence_name: str) -> int:
    statements = {
        "product_code_seq": "SELECT nextval('product_code_seq')",
        "product_serial_seq": "SELECT nextval('product_serial_seq')",
    }
    statement = statements.get(sequence_name)
    if statement is None:
        raise ValueError("Unknown product identifier sequence")
    if db.get_bind().dialect.name != "postgresql":
        raise HTTPException(
            status_code=503,
            detail="Automatic product identifiers require PostgreSQL sequences",
        )
    return int(db.execute(text(statement)).scalar_one())


def set_product_qr_status(db: Session, product_id: UUID, active: bool) -> None:
    qr_code = db.scalar(
        select(ProductQrCode)
        .where(ProductQrCode.product_id == product_id)
        .with_for_update()
    )
    if qr_code is None or qr_code.qr_revoked_at is not None:
        return
    qr_code.qr_active = active
    qr_code.qr_activated_at = datetime.now(UTC) if active else None


def patch_organization(organization, payload: OrganizationUpdate) -> None:
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(organization, key, value)
    if not payload.model_dump(exclude_unset=True):
        raise HTTPException(status_code=422, detail="Provide at least one field to update")


def duplicate_error(error: IntegrityError, resource: str) -> HTTPException:
    error_text = str(error.orig).lower()
    if "unique" in error_text or "duplicate" in error_text:
        return HTTPException(status_code=409, detail=f"{resource} already exists")
    raise error


@router.get("/products/categories", response_model=list[CategoryResponse])
def list_categories(
    db: DbSession,
    _: GovernmentAdmin,
    include_inactive: bool = False,
) -> list[CategoryResponse]:
    statement = select(ProductCategory).order_by(
        ProductCategory.created_at.desc(),
        ProductCategory.id.desc(),
    )
    if not include_inactive:
        statement = statement.where(ProductCategory.is_active.is_(True))
    return [
        CategoryResponse(
            id=item.id,
            name=item.name,
            parent_id=item.parent_id,
            is_active=item.is_active,
        )
        for item in db.scalars(statement)
    ]


@router.patch("/products/batches/{batch_id}", response_model=BatchListItem)
def update_batch(
    batch_id: UUID,
    payload: ProductBatchUpdate,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
) -> BatchListItem:
    batch = db.get(ProductBatch, batch_id)
    if batch is None:
        raise not_found("Product batch")
    values = payload.model_dump(exclude_unset=True)
    if not values:
        raise HTTPException(status_code=422, detail="Provide at least one batch field to update")
    manufacture_date = values.get("manufacture_date", batch.manufacture_date)
    expiry_date = values.get("expiry_date", batch.expiry_date)
    if manufacture_date and expiry_date and expiry_date < manufacture_date:
        raise HTTPException(
            status_code=422,
            detail="Expiry date must be on or after the manufacturing date",
        )
    for key, value in values.items():
        setattr(batch, key, value)
    product_name = db.scalar(select(Product.name).where(Product.id == batch.product_id))
    write_audit(
        db,
        actor,
        "product.batch_updated",
        request,
        batch.product_id,
        {"batch_id": str(batch.id), "fields": sorted(values)},
    )
    db.commit()
    db.refresh(batch)
    return BatchListItem(
        id=batch.id,
        product_id=batch.product_id,
        product_name=product_name,
        manufacturer_name=db.scalar(
            select(Manufacturer.name)
            .join(Product, Product.manufacturer_id == Manufacturer.id)
            .where(Product.id == batch.product_id)
        ),
        batch_code=batch.batch_code,
        manufacture_date=batch.manufacture_date,
        expiry_date=batch.expiry_date,
        quantity=batch.quantity,
        quality_status=batch.quality_status,
        inspection_status=batch.inspection_status,
        serial_count=len(batch.serials),
        created_at=batch.created_at,
    )


@router.post("/products/categories", response_model=CategoryResponse, status_code=201)
def create_category(
    payload: CategoryCreate,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
) -> CategoryResponse:
    if payload.parent_id:
        get_active_category(db, payload.parent_id)
    category = ProductCategory(name=payload.name, parent_id=payload.parent_id)
    db.add(category)
    try:
        db.flush()
        write_audit(db, actor, "product.category_created", request, category.id)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise duplicate_error(error, "Category name") from error
    return CategoryResponse(
        id=category.id,
        name=category.name,
        parent_id=category.parent_id,
        is_active=category.is_active,
    )


@router.patch("/products/categories/{category_id}", response_model=CategoryResponse)
def update_category(
    category_id: UUID,
    payload: CategoryCreate,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
) -> CategoryResponse:
    category = db.get(ProductCategory, category_id)
    if category is None:
        raise not_found("Category")
    if payload.parent_id == category.id:
        raise HTTPException(status_code=422, detail="A category cannot be its own parent")
    if payload.parent_id:
        get_active_category(db, payload.parent_id)
    category.name = payload.name
    category.parent_id = payload.parent_id
    try:
        write_audit(db, actor, "product.category_updated", request, category.id)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise duplicate_error(error, "Category name") from error
    return CategoryResponse(
        id=category.id,
        name=category.name,
        parent_id=category.parent_id,
        is_active=category.is_active,
    )


@router.post("/products/categories/{category_id}/archive", response_model=CategoryResponse)
def archive_category(
    category_id: UUID,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
) -> CategoryResponse:
    category = db.get(ProductCategory, category_id)
    if category is None:
        raise not_found("Category")
    if db.scalar(select(func.count()).select_from(Product).where(Product.category_id == category.id)):
        raise HTTPException(
            status_code=409,
            detail="This category is in use by products and cannot be archived",
        )
    category.is_active = False
    write_audit(db, actor, "product.category_archived", request, category.id)
    db.commit()
    return CategoryResponse(
        id=category.id,
        name=category.name,
        parent_id=category.parent_id,
        is_active=category.is_active,
    )


@router.get("/products/manufacturers", response_model=list[OrganizationResponse])
def list_manufacturers(
    db: DbSession,
    _: GovernmentAdmin,
    include_inactive: bool = False,
) -> list[OrganizationResponse]:
    statement = select(Manufacturer).order_by(Manufacturer.created_at.desc(), Manufacturer.id.desc())
    if not include_inactive:
        statement = statement.where(Manufacturer.is_active.is_(True))
    return [
        OrganizationResponse(
            id=item.id,
            name=item.name,
            country=item.country,
            is_active=item.is_active,
        )
        for item in db.scalars(statement)
    ]


@router.post("/products/manufacturers", response_model=OrganizationResponse, status_code=201)
def create_manufacturer(
    payload: OrganizationCreate,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
) -> OrganizationResponse:
    manufacturer = Manufacturer(name=payload.name, country=payload.country)
    db.add(manufacturer)
    try:
        db.flush()
        write_audit(db, actor, "product.manufacturer_created", request, manufacturer.id)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise duplicate_error(error, "Manufacturer") from error
    return OrganizationResponse(
        id=manufacturer.id,
        name=manufacturer.name,
        country=manufacturer.country,
        is_active=manufacturer.is_active,
    )


@router.patch("/products/manufacturers/{manufacturer_id}", response_model=OrganizationResponse)
def update_manufacturer(
    manufacturer_id: UUID,
    payload: OrganizationUpdate,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
) -> OrganizationResponse:
    manufacturer = db.get(Manufacturer, manufacturer_id)
    if manufacturer is None:
        raise not_found("Manufacturer")
    patch_organization(manufacturer, payload)
    try:
        write_audit(db, actor, "product.manufacturer_updated", request, manufacturer.id)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise duplicate_error(error, "Manufacturer") from error
    return OrganizationResponse(
        id=manufacturer.id,
        name=manufacturer.name,
        country=manufacturer.country,
        is_active=manufacturer.is_active,
    )


@router.get("/products/importers", response_model=list[OrganizationResponse])
def list_importers(
    db: DbSession,
    _: GovernmentAdmin,
    include_inactive: bool = False,
) -> list[OrganizationResponse]:
    statement = select(Importer).order_by(Importer.created_at.desc(), Importer.id.desc())
    if not include_inactive:
        statement = statement.where(Importer.is_active.is_(True))
    return [
        OrganizationResponse(
            id=item.id,
            name=item.name,
            country=item.country,
            is_active=item.is_active,
        )
        for item in db.scalars(statement)
    ]


@router.post("/products/importers", response_model=OrganizationResponse, status_code=201)
def create_importer(
    payload: OrganizationCreate,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
) -> OrganizationResponse:
    importer = Importer(name=payload.name, country=payload.country)
    db.add(importer)
    try:
        db.flush()
        write_audit(db, actor, "product.importer_created", request, importer.id)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise duplicate_error(error, "Importer") from error
    return OrganizationResponse(
        id=importer.id,
        name=importer.name,
        country=importer.country,
        is_active=importer.is_active,
    )


@router.patch("/products/importers/{importer_id}", response_model=OrganizationResponse)
def update_importer(
    importer_id: UUID,
    payload: OrganizationUpdate,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
) -> OrganizationResponse:
    importer = db.get(Importer, importer_id)
    if importer is None:
        raise not_found("Importer")
    patch_organization(importer, payload)
    try:
        write_audit(db, actor, "product.importer_updated", request, importer.id)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise duplicate_error(error, "Importer") from error
    return OrganizationResponse(
        id=importer.id,
        name=importer.name,
        country=importer.country,
        is_active=importer.is_active,
    )


@router.get("/products", response_model=ProductListResponse)
def list_products(
    db: DbSession,
    _: GovernmentAdmin,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    search: str | None = Query(default=None, max_length=180),
    category_id: UUID | None = None,
    brand: str | None = Query(default=None, max_length=120),
    manufacturer_id: UUID | None = None,
    status_filter: str | None = Query(default=None, alias="status", pattern=r"^(DRAFT|PENDING_REVIEW|APPROVED|REJECTED|SUSPENDED|RECALLED)$"),
    is_active: bool | None = None,
) -> ProductListResponse:
    filters = []
    if search:
        term = f"%{search.strip().lower()}%"
        filters.append(
            or_(
                func.lower(Product.product_code).like(term),
                func.lower(Product.name).like(term),
                func.lower(Product.brand).like(term),
            )
        )
    if category_id:
        filters.append(Product.category_id == category_id)
    if brand:
        filters.append(func.lower(Product.brand) == brand.strip().lower())
    if manufacturer_id:
        filters.append(Product.manufacturer_id == manufacturer_id)
    if status_filter:
        filters.append(Product.approval_status == status_filter)
    if is_active is not None:
        filters.append(Product.is_active.is_(is_active))

    total = db.scalar(select(func.count()).select_from(Product).where(*filters)) or 0
    products = db.scalars(
        product_query()
        .where(*filters)
        .order_by(Product.created_at.desc(), Product.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).unique()
    return ProductListResponse(
        items=[product_list_item(product) for product in products],
        page=page,
        page_size=page_size,
        total=total,
    )


@router.post("/products", response_model=ProductDetail, status_code=201)
async def create_product(
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
    settings: AppSettings,
    name: Annotated[str, Form(min_length=1, max_length=180)],
    brand: Annotated[str, Form(min_length=1, max_length=120)],
    category_id: Annotated[UUID, Form()],
    manufacturer_id: Annotated[UUID, Form()],
    country_of_origin: Annotated[str, Form(min_length=2, max_length=120)],
    importer_id: Annotated[UUID | None, Form()] = None,
    description: Annotated[str | None, Form(max_length=10000)] = None,
    quality_information: Annotated[str | None, Form(max_length=10000)] = None,
    product_quality: Annotated[str | None, Form()] = None,
    net_weight: Annotated[str | None, Form(max_length=80)] = None,
    packaging_information: Annotated[str | None, Form(max_length=10000)] = None,
    primary_image_url: Annotated[str | None, Form(max_length=2048)] = None,
    secondary_image_url: Annotated[str | None, Form(max_length=2048)] = None,
    file: Annotated[UploadFile | None, File()] = None,
) -> ProductDetail:
    try:
        payload = ProductCreate(
            name=name,
            brand=brand,
            category_id=category_id,
            manufacturer_id=manufacturer_id,
            importer_id=importer_id,
            country_of_origin=country_of_origin,
            description=description,
            quality_information=quality_information,
            product_quality=product_quality,
            net_weight=net_weight,
            packaging_information=packaging_information,
            primary_image_url=primary_image_url,
            secondary_image_url=secondary_image_url,
        )
    except ValidationError as error:
        raise RequestValidationError(error.errors()) from error
    if file is None and payload.primary_image_url is None:
        raise HTTPException(
            status_code=422,
            detail="A product image upload or primary image URL is required",
        )
    get_active_category(db, payload.category_id)
    get_manufacturer(db, payload.manufacturer_id)
    get_importer(db, payload.importer_id)
    product_number = next_product_sequence_value(db, "product_code_seq")
    serial_number = f"HP-{next_product_sequence_value(db, 'product_serial_seq')}"
    product_image_path = await store_product_image(file, settings) if file else None
    qr_image_path: str | None = None
    verification_token = create_verification_token()
    product = Product(
        **payload.model_dump(),
        product_code=f"HP-PRD-{product_number:06d}",
        serial_number=serial_number,
        created_by_user_id=actor.id,
        approval_status="DRAFT",
        image_path=product_image_path,
    )
    try:
        db.add(product)
        db.flush()
        qr_image_path = save_qr_image(verification_token, product.id, settings)
        db.add(
            ProductQrCode(
                product_id=product.id,
                token_hash=hash_verification_token(verification_token),
                image_path=qr_image_path,
            )
        )
        db.add(
            ProductScan(
                product_id=product.id,
                result="NOT_APPROVED",
                scan_type="SYSTEM_REGISTRATION",
                token_hash=hash_verification_token(verification_token),
            )
        )
        db.add(
            ProductApprovalHistory(
                product_id=product.id,
                actor_user_id=actor.id,
                action="CREATE",
                previous_status="",
                new_status="DRAFT",
                note="Product registered",
            )
        )
        write_audit(db, actor, "product.created", request, product.id)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if product_image_path:
            delete_product_image(product_image_path, settings)
        if qr_image_path:
            delete_media(qr_image_path, settings)
        raise duplicate_error(error, "Generated product identifier") from error
    except Exception:
        db.rollback()
        if product_image_path:
            delete_product_image(product_image_path, settings)
        if qr_image_path:
            delete_media(qr_image_path, settings)
        raise
    db.refresh(product)
    return product_detail(db, product)


@router.post("/products/{product_id}/qr", response_model=ProductDetail)
def generate_product_qr(
    product_id: UUID,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
    settings: AppSettings,
) -> ProductDetail:
    product = db.scalar(
        product_query().where(Product.id == product_id).with_for_update(of=Product)
    )
    if product is None:
        raise not_found("Product")
    existing_qr = db.scalar(
        select(ProductQrCode)
        .where(ProductQrCode.product_id == product.id)
        .with_for_update()
    )
    if existing_qr is not None:
        product.qr_code = existing_qr
        return product_detail(db, product)

    token = create_verification_token()
    qr_image_path: str | None = None
    try:
        qr_image_path = save_qr_image(token, product.id, settings)
        db.add(
            ProductQrCode(
                product_id=product.id,
                token_hash=hash_verification_token(token),
                image_path=qr_image_path,
                qr_active=product.approval_status == "APPROVED" and product.is_active,
                qr_activated_at=(
                    datetime.now(UTC)
                    if product.approval_status == "APPROVED" and product.is_active
                    else None
                ),
            )
        )
        write_audit(db, actor, "product.qr_generated", request, product.id)
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if qr_image_path:
            delete_media(qr_image_path, settings)
        raise duplicate_error(error, "Product QR credential") from error
    except Exception:
        db.rollback()
        if qr_image_path:
            delete_media(qr_image_path, settings)
        raise

    db.expire(product, ["qr_code"])
    db.refresh(product)
    return product_detail(db, product)


@router.get("/products/{product_id:uuid}", response_model=ProductDetail)
def get_product(
    product_id: UUID,
    db: DbSession,
    _: GovernmentAdmin,
) -> ProductDetail:
    product = db.scalar(product_query().where(Product.id == product_id))
    if product is None:
        raise not_found("Product")
    return product_detail(db, product)


@router.patch("/products/{product_id}", response_model=ProductDetail)
def update_product(
    product_id: UUID,
    payload: ProductUpdate,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
) -> ProductDetail:
    batch_id = lock_registration_batch_for_product(db, product_id)
    product = db.scalar(
        product_query().where(Product.id == product_id).with_for_update(of=Product)
    )
    if product is None:
        raise not_found("Product")
    values = payload.model_dump(exclude_unset=True)
    if not values:
        return product_detail(db, product)
    if "category_id" in values and values["category_id"] != product.category_id:
        get_active_category(db, values["category_id"])
    if "manufacturer_id" in values and values["manufacturer_id"] != product.manufacturer_id:
        get_manufacturer(db, values["manufacturer_id"])
    if "importer_id" in values and values["importer_id"] != product.importer_id:
        get_importer(db, values["importer_id"])

    previous_status = product.approval_status
    for key, value in values.items():
        setattr(product, key, value)
    if previous_status == "APPROVED":
        product.approval_status = "PENDING_REVIEW"
        set_product_qr_status(db, product.id, False)
        db.execute(
            update(ProductSerial)
            .where(ProductSerial.batch_id.in_(select(ProductBatch.id).where(ProductBatch.product_id == product.id)))
            .values(qr_active=False, qr_activated_at=None)
        )
    if previous_status != product.approval_status:
        db.add(
            ProductApprovalHistory(
                product_id=product.id,
                actor_user_id=actor.id,
                action="EDIT",
                previous_status=previous_status,
                new_status=product.approval_status,
                note="Approved product details changed; re-review required",
            )
        )
    write_audit(db, actor, "product.updated", request, product.id, {"fields": sorted(values)})
    if batch_id:
        synchronize_registration_batch_status(db, batch_id)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        raise duplicate_error(error, "Product code") from error
    db.refresh(product)
    return product_detail(db, product)


@router.post("/products/{product_id}/archive", status_code=204)
def archive_product(
    product_id: UUID,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
) -> Response:
    product = db.get(Product, product_id)
    if product is None:
        raise not_found("Product")
    if product.is_active:
        product.is_active = False
        set_product_qr_status(db, product.id, False)
        db.execute(
            update(ProductSerial)
            .where(ProductSerial.batch_id.in_(select(ProductBatch.id).where(ProductBatch.product_id == product.id)))
            .values(qr_active=False, qr_activated_at=None)
        )
        write_audit(db, actor, "product.archived", request, product.id)
        db.commit()
    return Response(status_code=204)


@router.post("/products/{product_id}/image", response_model=ProductDetail)
async def upload_product_image(
    product_id: UUID,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
    settings: AppSettings,
    file: Annotated[UploadFile, File()],
) -> ProductDetail:
    batch_id = lock_registration_batch_for_product(db, product_id)
    product = db.scalar(product_query().where(Product.id == product_id).with_for_update(of=Product))
    if product is None:
        raise not_found("Product")
    relative_path = await store_product_image(file, settings)
    old_path = product.image_path
    previous_status = product.approval_status
    product.image_path = relative_path
    if previous_status == "APPROVED":
        product.approval_status = "PENDING_REVIEW"
        set_product_qr_status(db, product.id, False)
        db.execute(
            update(ProductSerial)
            .where(ProductSerial.batch_id.in_(select(ProductBatch.id).where(ProductBatch.product_id == product.id)))
            .values(qr_active=False, qr_activated_at=None)
        )
    if batch_id and previous_status != product.approval_status:
        synchronize_registration_batch_status(db, batch_id)
        db.add(
            ProductApprovalHistory(
                product_id=product.id,
                actor_user_id=actor.id,
                action="EDIT",
                previous_status=previous_status,
                new_status="PENDING_REVIEW",
                note="Product image changed; re-review required",
            )
        )
    write_audit(db, actor, "product.image_uploaded", request, product.id)
    try:
        db.commit()
    except Exception:
        db.rollback()
        delete_product_image(relative_path, settings)
        raise
    delete_product_image_if_unreferenced(db, old_path, settings)
    db.refresh(product)
    return product_detail(db, product)


@router.delete("/products/{product_id}/image", status_code=204)
def remove_product_image(
    product_id: UUID,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
    settings: AppSettings,
) -> Response:
    batch_id = lock_registration_batch_for_product(db, product_id)
    product = db.scalar(
        product_query().where(Product.id == product_id).with_for_update(of=Product)
    )
    if product is None:
        raise not_found("Product")
    if not product.image_path:
        raise not_found("Product image")
    old_path = product.image_path
    previous_status = product.approval_status
    product.image_path = None
    if previous_status == "APPROVED":
        product.approval_status = "PENDING_REVIEW"
        set_product_qr_status(db, product.id, False)
        db.execute(
            update(ProductSerial)
            .where(
                ProductSerial.batch_id.in_(
                    select(ProductBatch.id).where(ProductBatch.product_id == product.id)
                )
            )
            .values(qr_active=False, qr_activated_at=None)
        )
        db.add(
            ProductApprovalHistory(
                product_id=product.id,
                actor_user_id=actor.id,
                action="EDIT",
                previous_status=previous_status,
                new_status="PENDING_REVIEW",
                note="Product image removed; re-review required",
            )
        )
    write_audit(db, actor, "product.image_removed", request, product.id)
    if batch_id:
        synchronize_registration_batch_status(db, batch_id)
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    delete_product_image_if_unreferenced(db, old_path, settings)
    return Response(status_code=204)


@router.get("/products/{product_id}/image")
def download_product_image(
    product_id: UUID,
    db: DbSession,
    _: GovernmentAdmin,
    settings: AppSettings,
) -> Response:
    product = db.get(Product, product_id)
    if product is None:
        raise not_found("Product")
    if not product.image_path:
        raise not_found("Product image")
    stored_image = read_product_image(product.image_path, settings)
    if stored_image is None:
        raise not_found("Product image")
    return Response(
        stored_image.content,
        media_type=stored_image.content_type,
        headers={"Cache-Control": "private, no-store"},
    )


@router.post("/products/{product_id}/approval", response_model=ProductDetail)
def change_product_approval(
    product_id: UUID,
    payload: ProductApprovalRequest,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
    settings: AppSettings,
) -> ProductDetail:
    batch_id = lock_registration_batch_for_product(db, product_id)
    product = db.scalar(
        product_query().where(Product.id == product_id).with_for_update(of=Product)
    )
    if product is None:
        raise not_found("Product")
    action = payload.action
    new_status = APPROVAL_TRANSITIONS[action].get(product.approval_status)
    if new_status is None:
        raise HTTPException(
            status_code=409,
            detail=f"Cannot {action.lower()} a product in {product.approval_status} status",
        )
    if action in {"SUBMIT", "APPROVE", "PUBLISH"} and not product.is_active:
        raise HTTPException(
            status_code=409,
            detail="An inactive product cannot be submitted, approved, or published",
        )
    old_status = product.approval_status
    product.approval_status = new_status
    activating = action in {"APPROVE", "PUBLISH"}
    set_product_qr_status(db, product.id, activating)
    serial_ids = select(ProductSerial.id).join(ProductBatch).where(
        ProductBatch.product_id == product.id,
        ProductSerial.qr_revoked_at.is_(None),
    )
    if activating:
        db.execute(
            update(ProductSerial)
            .where(ProductSerial.id.in_(serial_ids))
            .values(qr_active=True, qr_activated_at=datetime.now(UTC))
        )
    elif action in {"REJECT", "SUSPEND", "RECALL"}:
        db.execute(
            update(ProductSerial)
            .where(ProductSerial.id.in_(serial_ids))
            .values(qr_active=False, qr_activated_at=None)
        )
    db.add(
        ProductApprovalHistory(
            product_id=product.id,
            actor_user_id=actor.id,
            action=action,
            previous_status=old_status,
            new_status=new_status,
            note=payload.note,
        )
    )
    write_audit(db, actor, f"product.{action.lower()}", request, product.id)
    if batch_id:
        synchronize_registration_batch_status(db, batch_id)
    db.commit()
    db.refresh(product)
    owner_profile = db.scalar(
        select(CustomerProfile).where(CustomerProfile.user_id == product.created_by_user_id)
    )
    if owner_profile and owner_profile.sms_enabled and owner_profile.phone_number and settings.sms_enabled and action in {"APPROVE", "REJECT", "SUSPEND", "RECALL"}:
        language = owner_profile.preferred_language
        templates = {
            "APPROVE": ("Hambalyo! Alaabtaada waxaa si rasmi ah u ansixiyay Hubiye Pro.", "Congratulations! Your product has been officially approved by Hubiye Pro."),
            "REJECT": ("Alaabtaada lama ansixin. Fadlan gal akoonkaaga si aad u aragto faahfaahinta.", "Your product was not approved. Please log in to view the details."),
            "SUSPEND": ("Ogeysiis muhiim ah: Alaabtaada waa la hakiyay. Fadlan gal akoonkaaga.", "Important notice: Your product has been suspended. Please log in to view details."),
            "RECALL": ("Ogeysiis muhiim ah: Alaabtan waxaa dib looga celiyay suuqa. Fadlan ha isticmaalin.", "Important notice: This product has been recalled. Please do not use."),
        }
        try:
            send_sms(db, settings, recipient=owner_profile.phone_number, message=templates[action][0 if language == "so" else 1], message_type=f"PRODUCT_{action}", language=language, user_id=owner_profile.user_id)
        except SmsError:
            logger.warning("Product approval changed but owner SMS was not accepted")
    return product_detail(db, product)


@router.post("/serials/{serial_id}/revoke", response_model=ProductSerialResponse)
def revoke_product_serial(
    serial_id: UUID,
    payload: QRRevocationRequest,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
) -> ProductSerialResponse:
    serial = db.scalar(
        select(ProductSerial)
        .where(ProductSerial.id == serial_id)
        .with_for_update()
    )
    if serial is None:
        raise not_found("Product serial")
    if serial.qr_revoked_at is None:
        serial.qr_active = False
        serial.qr_activated_at = None
        serial.qr_revoked_at = datetime.now(UTC)
        serial.qr_revoked_by_user_id = actor.id
        serial.qr_revocation_reason = payload.reason
        add_auth_audit(
            db,
            "product.qr_revoked",
            request,
            actor_user_id=actor.id,
            metadata={"serial_id": str(serial.id), "reason": payload.reason},
        )
        db.commit()
        db.refresh(serial)
    return ProductSerialResponse(
        id=serial.id,
        serial_number=serial.serial_number,
        qr_active=serial.qr_active,
        qr_revoked_at=serial.qr_revoked_at,
        qr_revocation_reason=serial.qr_revocation_reason,
        qr_download_url=None,
    )


@router.post("/products/{product_id}/batches", response_model=ProductBatchResponse, status_code=201)
def create_product_batch(
    product_id: UUID,
    payload: ProductBatchCreate,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
    settings: AppSettings,
) -> ProductBatchResponse:
    product = db.scalar(
        select(Product).where(Product.id == product_id).with_for_update()
    )
    if product is None:
        raise not_found("Product")
    batch = ProductBatch(
        product_id=product.id,
        batch_code=payload.batch_code,
        manufacture_date=payload.manufacture_date,
        expiry_date=payload.expiry_date,
        quantity=payload.quantity,
        quality_status=payload.quality_status,
        inspection_status=payload.inspection_status,
    )
    db.add(batch)
    saved_paths: list[str] = []
    serials: list[ProductSerial] = []
    try:
        db.flush()
        for index in range(payload.quantity):
            serial_id = uuid4()
            serial_number = (
                payload.serial_numbers[index]
                if payload.serial_numbers is not None
                else f"PKG-{uuid4().hex.upper()}"
            )
            token = create_verification_token()
            qr_path = save_qr_image(token, serial_id, settings)
            saved_paths.append(qr_path)
            serials.append(
                ProductSerial(
                    id=serial_id,
                    batch_id=batch.id,
                    serial_number=serial_number,
                    qr_token_hash=hash_verification_token(token),
                    qr_image_path=qr_path,
                    qr_active=product.approval_status == "APPROVED" and product.is_active,
                    qr_activated_at=(
                        datetime.now(UTC)
                        if product.approval_status == "APPROVED" and product.is_active
                        else None
                    ),
                )
            )
        db.add_all(serials)
        write_audit(
            db,
            actor,
            "product.batch_created",
            request,
            product.id,
            {"batch_id": str(batch.id), "quantity": payload.quantity},
        )
        db.commit()
    except IntegrityError as error:
        db.rollback()
        for path in saved_paths:
            delete_media(path, settings)
        raise duplicate_error(error, "Batch code or package serial") from error
    except Exception:
        db.rollback()
        for path in saved_paths:
            delete_media(path, settings)
        raise
    return ProductBatchResponse(
        id=batch.id,
        batch_code=batch.batch_code,
        manufacture_date=batch.manufacture_date,
        expiry_date=batch.expiry_date,
        quantity=batch.quantity,
        quality_status=batch.quality_status,
        inspection_status=batch.inspection_status,
        serials=[
            ProductSerialResponse(
                id=serial.id,
                serial_number=serial.serial_number,
                qr_active=serial.qr_active,
                qr_revoked_at=serial.qr_revoked_at,
                qr_revocation_reason=serial.qr_revocation_reason,
                qr_download_url=(
                    f"/api/v1/admin/serials/{serial.id}/qr.png" if serial.qr_active else None
                ),
            )
            for serial in serials
        ],
    )


@router.post(
    "/products/batches/{batch_id}/serials/generate-missing",
    response_model=BatchListItem,
)
def generate_missing_batch_serials(
    batch_id: UUID,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
    settings: AppSettings,
) -> BatchListItem:
    batch = db.scalar(
        select(ProductBatch).where(ProductBatch.id == batch_id).with_for_update()
    )
    if batch is None:
        raise not_found("Product batch")

    product = db.scalar(
        select(Product)
        .where(Product.id == batch.product_id)
        .with_for_update()
    )
    if product is None:
        raise not_found("Product")

    serial_count = db.scalar(
        select(func.count()).select_from(ProductSerial).where(ProductSerial.batch_id == batch.id)
    ) or 0
    missing_count = max(batch.quantity - serial_count, 0)
    if missing_count:
        saved_paths: list[str] = []
        serials: list[ProductSerial] = []
        try:
            for _ in range(missing_count):
                serial_id = uuid4()
                token = create_verification_token()
                qr_path = save_qr_image(token, serial_id, settings)
                saved_paths.append(qr_path)
                serials.append(
                    ProductSerial(
                        id=serial_id,
                        batch_id=batch.id,
                        serial_number=f"PKG-{uuid4().hex.upper()}",
                        qr_token_hash=hash_verification_token(token),
                        qr_image_path=qr_path,
                        qr_active=product.approval_status == "APPROVED" and product.is_active,
                        qr_activated_at=(
                            datetime.now(UTC)
                            if product.approval_status == "APPROVED" and product.is_active
                            else None
                        ),
                    )
                )
            db.add_all(serials)
            write_audit(
                db,
                actor,
                "product.batch_serials_generated",
                request,
                product.id,
                {"batch_id": str(batch.id), "quantity": missing_count},
            )
            db.commit()
            serial_count += len(serials)
        except IntegrityError as error:
            db.rollback()
            for path in saved_paths:
                delete_media(path, settings)
            raise duplicate_error(error, "Generated package serial") from error
        except Exception:
            db.rollback()
            for path in saved_paths:
                delete_media(path, settings)
            raise

    return BatchListItem(
        id=batch.id,
        product_id=product.id,
        product_name=product.name,
        manufacturer_name=product.manufacturer.name,
        batch_code=batch.batch_code,
        manufacture_date=batch.manufacture_date,
        expiry_date=batch.expiry_date,
        quantity=batch.quantity,
        quality_status=batch.quality_status,
        inspection_status=batch.inspection_status,
        serial_count=serial_count,
        created_at=batch.created_at,
    )


@router.get("/products/batches", response_model=list[BatchListItem])
def list_batches(
    db: DbSession,
    _: GovernmentAdmin,
    product_id: UUID | None = None,
) -> list[BatchListItem]:
    statement = (
        select(ProductBatch, Product.name, Manufacturer.name)
        .join(Product, Product.id == ProductBatch.product_id)
        .join(Manufacturer, Manufacturer.id == Product.manufacturer_id)
        .order_by(ProductBatch.created_at.desc(), ProductBatch.id.desc())
    )
    if product_id:
        statement = statement.where(ProductBatch.product_id == product_id)
    return [
        BatchListItem(
            id=batch.id,
            product_id=batch.product_id,
            product_name=product_name,
            batch_code=batch.batch_code,
            manufacture_date=batch.manufacture_date,
            expiry_date=batch.expiry_date,
            quantity=batch.quantity,
            quality_status=batch.quality_status,
            inspection_status=batch.inspection_status,
            manufacturer_name=manufacturer_name,
            serial_count=len(batch.serials),
            created_at=batch.created_at,
        )
        for batch, product_name, manufacturer_name in db.execute(
            statement.options(selectinload(ProductBatch.serials))
        )
    ]


@router.get("/serials")
def list_serials(
    db: DbSession,
    _: GovernmentAdmin,
    product_id: UUID | None = None,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=200),
) -> list[dict]:
    statement = (
        select(
            ProductSerial,
            ProductBatch.batch_code,
            Product.name,
            Product.id,
            Product.product_code,
        )
        .join(ProductBatch, ProductBatch.id == ProductSerial.batch_id)
        .join(Product, Product.id == ProductBatch.product_id)
        .order_by(ProductSerial.created_at.desc(), ProductSerial.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    if product_id:
        statement = statement.where(Product.id == product_id)
    return [
        {
            "id": str(serial.id),
            "serial_number": serial.serial_number,
            "product_id": str(pid),
            "product_name": product_name,
            "product_code": product_code,
            "batch_code": batch_code,
            "qr_active": serial.qr_active,
            "qr_revoked_at": serial.qr_revoked_at.isoformat() if serial.qr_revoked_at else None,
            "qr_revocation_reason": serial.qr_revocation_reason,
            "qr_download_url": (
                f"/api/v1/admin/serials/{serial.id}/qr.png" if serial.qr_active else None
            ),
        }
        for serial, batch_code, product_name, pid, product_code in db.execute(statement)
    ]


@router.get("/product-qrs", response_model=list[ProductQrListItem])
def list_product_qrs(
    db: DbSession,
    _: GovernmentAdmin,
    product_id: UUID | None = None,
) -> list[ProductQrListItem]:
    statement = (
        select(ProductQrCode, Product)
        .join(Product, Product.id == ProductQrCode.product_id)
        .order_by(ProductQrCode.created_at.desc(), ProductQrCode.id.desc())
    )
    if product_id:
        statement = statement.where(Product.id == product_id)
    return [
        ProductQrListItem(
            id=qr_code.id,
            product_id=product.id,
            product_name=product.name,
            product_code=product.product_code,
            serial_number=product.serial_number,
            qr_active=qr_code.qr_active,
            qr_revoked_at=qr_code.qr_revoked_at,
            qr_revocation_reason=qr_code.qr_revocation_reason,
            qr_download_url=(
                f"/api/v1/admin/products/{product.id}/qr.png"
                if qr_code.qr_active
                else None
            ),
            created_at=qr_code.created_at,
        )
        for qr_code, product in db.execute(statement)
    ]


def product_qr_print_statement(
    from_date: date,
    to_date: date,
    category_id: UUID | None,
    manufacturer_id: UUID | None,
    product_search: str | None,
):
    timezone = ZoneInfo("Africa/Mogadishu")
    start_at = datetime.combine(from_date, time.min, tzinfo=timezone).astimezone(UTC)
    end_before = datetime.combine(
        to_date + timedelta(days=1), time.min, tzinfo=timezone
    ).astimezone(UTC)
    statement = (
        select(ProductQrCode, Product)
        .join(Product, Product.id == ProductQrCode.product_id)
        .join(ProductCategory, ProductCategory.id == Product.category_id)
        .join(Manufacturer, Manufacturer.id == Product.manufacturer_id)
        .where(
            ProductQrCode.created_at >= start_at,
            ProductQrCode.created_at < end_before,
            ProductQrCode.qr_revoked_at.is_(None),
            Product.is_active.is_(True),
        )
    )
    if category_id:
        statement = statement.where(Product.category_id == category_id)
    if manufacturer_id:
        statement = statement.where(Product.manufacturer_id == manufacturer_id)
    search = product_search.strip() if product_search else ""
    if search:
        pattern = f"%{search}%"
        statement = statement.where(
            or_(
                Product.name.ilike(pattern),
                Product.product_code.ilike(pattern),
                Product.serial_number.ilike(pattern),
                Product.brand.ilike(pattern),
                ProductCategory.name.ilike(pattern),
                Manufacturer.name.ilike(pattern),
            )
        )
    return statement.order_by(ProductQrCode.created_at.desc(), ProductQrCode.id)


def product_qr_print_rows(
    db: Session,
    from_date: date,
    to_date: date,
    category_id: UUID | None,
    manufacturer_id: UUID | None,
    product_search: str | None,
) -> list[tuple[ProductQrCode, Product]]:
    if from_date > to_date:
        raise HTTPException(status_code=422, detail="From date must not be after To date")
    rows = db.execute(
        product_qr_print_statement(
            from_date, to_date, category_id, manufacturer_id, product_search
        )
    ).all()
    serial_numbers = [product.serial_number for _, product in rows]
    token_hashes = [qr_code.token_hash for qr_code, _ in rows]
    if len(serial_numbers) != len(set(serial_numbers)) or len(token_hashes) != len(
        set(token_hashes)
    ):
        raise HTTPException(
            status_code=409,
            detail="Duplicate product serial numbers or QR credentials prevent printing.",
        )
    return rows


@router.get("/product-qr-printing/records")
def list_product_qr_print_records(
    db: DbSession,
    _: GovernmentAdmin,
    from_date: date,
    to_date: date,
    category_id: UUID | None = None,
    manufacturer_id: UUID | None = None,
    product_search: str | None = Query(default=None, max_length=120),
) -> list[dict[str, str | bool]]:
    rows = product_qr_print_rows(
        db, from_date, to_date, category_id, manufacturer_id, product_search
    )
    records = []
    for qr_code, product in rows:
        registered_at = qr_code.created_at
        if registered_at.tzinfo is None:
            registered_at = registered_at.replace(tzinfo=UTC)
        records.append(
            {
                "qr_id": str(qr_code.id),
                "product_id": str(product.id),
                "serial_number": product.serial_number,
                "qr_active": qr_code.qr_active,
                "registered_at": registered_at.isoformat(),
                "product_name": product.name,
                "product_code": product.product_code,
                "category": product.category.name,
                "manufacturer": product.manufacturer.name,
            }
        )
    return records


@router.get("/product-qr-printing.pdf")
def download_product_qr_print_pdf(
    db: DbSession,
    _: GovernmentAdmin,
    settings: AppSettings,
    from_date: date,
    to_date: date,
    category_id: UUID | None = None,
    manufacturer_id: UUID | None = None,
    product_search: str | None = Query(default=None, max_length=120),
) -> Response:
    rows = product_qr_print_rows(
        db, from_date, to_date, category_id, manufacturer_id, product_search
    )
    if not rows:
        raise HTTPException(
            status_code=404,
            detail="No non-revoked product QR codes match the selected filters.",
        )

    labels = []
    for qr_code, product in rows:
        try:
            stored_image = read_media(qr_code.image_path, settings)
        except ValueError as error:
            raise HTTPException(
                status_code=409, detail="A product QR image path is invalid."
            ) from error
        if stored_image is None:
            raise HTTPException(status_code=404, detail="A registered product QR image is missing.")
        labels.append((product.serial_number, stored_image.content))

    try:
        pdf_content = create_product_qr_print_pdf(labels)
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    return Response(
        content=pdf_content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'attachment; filename="hubiye-product-qr-labels.pdf"',
            "Cache-Control": "private, no-store",
        },
    )


def active_qr_serial(db: Session, serial_id: UUID) -> ProductSerial:
    serial = db.scalar(
        select(ProductSerial)
        .join(ProductBatch, ProductBatch.id == ProductSerial.batch_id)
        .join(Product, Product.id == ProductBatch.product_id)
        .where(
            ProductSerial.id == serial_id,
            ProductSerial.qr_active.is_(True),
            Product.approval_status == "APPROVED",
            Product.is_active.is_(True),
            ProductSerial.qr_revoked_at.is_(None),
        )
    )
    if serial is None:
        raise not_found("Active approved QR code")
    return serial


def active_qr_product(db: Session, product_id: UUID) -> tuple[Product, ProductQrCode]:
    row = db.execute(
        select(Product, ProductQrCode)
        .join(ProductQrCode, ProductQrCode.product_id == Product.id)
        .where(
            Product.id == product_id,
            ProductQrCode.qr_active.is_(True),
            ProductQrCode.qr_revoked_at.is_(None),
            Product.approval_status == "APPROVED",
            Product.is_active.is_(True),
        )
    ).first()
    if row is None:
        raise not_found("Active approved product QR code")
    return row


@router.get("/products/{product_id}/qr.png")
def download_product_qr_png(
    product_id: UUID,
    db: DbSession,
    _: GovernmentAdmin,
    settings: AppSettings,
) -> Response:
    product, qr_code = active_qr_product(db, product_id)
    stored_image = read_media(qr_code.image_path, settings)
    if stored_image is None:
        raise not_found("QR image")
    return Response(
        stored_image.content,
        media_type=stored_image.content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{product.serial_number}.png"',
            "Cache-Control": "private, no-store",
        },
    )


@router.post("/products/{product_id}/qr/revoke", response_model=ProductDetail)
def revoke_product_qr(
    product_id: UUID,
    payload: QRRevocationRequest,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
) -> ProductDetail:
    product = db.scalar(product_query().where(Product.id == product_id).with_for_update(of=Product))
    if product is None:
        raise not_found("Product")
    qr_code = db.scalar(
        select(ProductQrCode)
        .where(ProductQrCode.product_id == product.id)
        .with_for_update()
    )
    if qr_code is None:
        raise not_found("Product QR code")
    if qr_code.qr_revoked_at is None:
        qr_code.qr_active = False
        qr_code.qr_activated_at = None
        qr_code.qr_revoked_at = datetime.now(UTC)
        qr_code.qr_revoked_by_user_id = actor.id
        qr_code.qr_revocation_reason = payload.reason
        write_audit(
            db,
            actor,
            "product.qr_revoked",
            request,
            product.id,
            {"serial_number": product.serial_number, "reason": payload.reason},
        )
        db.commit()
        db.refresh(product)
    return product_detail(db, product)


@router.get("/serials/{serial_id}/qr.png")
def download_qr_png(
    serial_id: UUID,
    db: DbSession,
    _: GovernmentAdmin,
    settings: AppSettings,
) -> Response:
    serial = active_qr_serial(db, serial_id)
    if not serial.qr_image_path:
        raise not_found("QR image")
    stored_image = read_media(serial.qr_image_path, settings)
    if stored_image is None:
        raise not_found("QR image")
    return Response(
        stored_image.content,
        media_type=stored_image.content_type,
        headers={
            "Content-Disposition": f'attachment; filename="{serial.serial_number}.png"',
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/products/{product_id}/qr-labels.pdf")
def download_qr_label_sheet(
    product_id: UUID,
    db: DbSession,
    _: GovernmentAdmin,
    settings: AppSettings,
) -> Response:
    product = db.get(Product, product_id)
    if product is None:
        raise not_found("Product")
    if product.approval_status != "APPROVED" or not product.is_active:
        raise HTTPException(status_code=409, detail="QR labels require an active approved product")
    serial_labels = []
    for serial_number, path, batch_code in db.execute(
            select(ProductSerial.serial_number, ProductSerial.qr_image_path, ProductBatch.batch_code)
            .join(ProductBatch, ProductBatch.id == ProductSerial.batch_id)
            .where(
                ProductBatch.product_id == product.id,
                ProductSerial.qr_active.is_(True),
                ProductSerial.qr_image_path.is_not(None),
            )
            .order_by(ProductSerial.serial_number)
        ):
        if not path:
            continue
        try:
            stored_image = read_media(path, settings)
        except ValueError as error:
            raise HTTPException(status_code=409, detail="A serial QR image path is invalid") from error
        if stored_image is not None:
            serial_labels.append(
                (serial_number, stored_image.content, product.name, product.product_code, batch_code)
            )
    product_qr = db.scalar(
        select(ProductQrCode).where(
            ProductQrCode.product_id == product.id,
            ProductQrCode.qr_active.is_(True),
            ProductQrCode.qr_revoked_at.is_(None),
        )
    )
    if product_qr:
        try:
            stored_image = read_media(product_qr.image_path, settings)
        except ValueError as error:
            raise HTTPException(status_code=409, detail="The product QR image path is invalid") from error
        if stored_image is not None:
            serial_labels.insert(
                0,
                (
                    product.serial_number,
                    stored_image.content,
                    product.name,
                    product.product_code,
                    "—",
                ),
            )
    if not serial_labels:
        raise not_found("Active QR labels")
    output = BytesIO()
    pdf_content = create_label_sheet(serial_labels, output)
    return Response(
        content=pdf_content or output.getvalue(),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="hubiye-{product.product_code}-qr-labels.pdf"',
            "Cache-Control": "private, no-store",
        },
    )


@router.get("/qr-labels.pdf")
def export_qr_labels(
    db: DbSession,
    _: GovernmentAdmin,
    settings: AppSettings,
    start_date: Annotated[date | None, Query()] = None,
    end_date: Annotated[date | None, Query()] = None,
    category_id: Annotated[UUID | None, Query()] = None,
    manufacturer_id: Annotated[UUID | None, Query()] = None,
    serial_ids: Annotated[list[UUID] | None, Query()] = None,
) -> Response:
    if start_date and end_date and start_date > end_date:
        raise HTTPException(status_code=422, detail="Start date must not be after end date")
    conditions = [
        ProductSerial.qr_active.is_(True), ProductSerial.qr_image_path.is_not(None),
        Product.approval_status == "APPROVED", Product.is_active.is_(True),
    ]
    if start_date:
        conditions.append(ProductSerial.created_at >= datetime.combine(start_date, time.min, tzinfo=UTC))
    if end_date:
        conditions.append(ProductSerial.created_at < datetime.combine(end_date + timedelta(days=1), time.min, tzinfo=UTC))
    if category_id:
        conditions.append(Product.category_id == category_id)
    if manufacturer_id:
        conditions.append(Product.manufacturer_id == manufacturer_id)
    if serial_ids is not None:
        if not serial_ids:
            raise HTTPException(status_code=422, detail="Select at least one QR code")
        conditions.append(ProductSerial.id.in_(set(serial_ids)))
    rows = db.execute(
        select(ProductSerial.id, ProductSerial.serial_number, ProductSerial.qr_image_path,
               ProductSerial.created_at, Product.name, Product.product_code, ProductBatch.batch_code)
        .join(ProductBatch, ProductBatch.id == ProductSerial.batch_id)
        .join(Product, Product.id == ProductBatch.product_id)
        .where(*conditions)
        .order_by(ProductSerial.created_at.desc(), ProductSerial.id)
    ).all()
    # Product-level QR credentials are included in exports only when explicitly selected by product id is unsupported;
    # this export covers package serial QR codes, which have an unambiguous printed serial relationship.
    seen = set()
    labels = []
    for serial_id, serial_number, path, generated_at, name, code, batch_code in rows:
        if serial_id in seen:
            continue
        seen.add(serial_id)
        try:
            stored_image = read_media(path, settings)
        except ValueError as error:
            raise HTTPException(status_code=409, detail="A serial QR image path is invalid") from error
        if stored_image is not None:
            labels.append((serial_number, stored_image.content, name, code, batch_code, generated_at))
    if not labels:
        raise HTTPException(status_code=404, detail="No QR labels match the selected filters")
    output = BytesIO()
    pdf_content = create_label_sheet(labels, output)
    return Response(content=pdf_content or output.getvalue(), media_type="application/pdf", headers={
        "Content-Disposition": 'attachment; filename="hubiye-qr-labels.pdf"',
        "Cache-Control": "private, no-store",
    })


@router.get(
    "/products/{product_id}/cities",
    response_model=ProductCitiesResponse,
)
def get_product_cities(
    product_id: UUID,
    db: DbSession,
    _: GovernmentAdmin,
) -> ProductCitiesResponse:
    product = db.get(Product, product_id)
    if product is None:
        raise not_found("Product")
    cities = sorted(
        product.available_cities,
        key=lambda city: (city.created_at, city.id.int),
        reverse=True,
    )
    regions = {
        region.id: region.name
        for region in db.scalars(
            select(Region).where(Region.id.in_([city.region_id for city in cities]))
        ).all()
    }
    return ProductCitiesResponse(
        product_id=product.id,
        cities=[
            ProductCityResponse(
                id=city.id,
                name=city.name,
                region_id=city.region_id,
                region=regions[city.region_id],
            )
            for city in cities
        ],
    )


@router.put(
    "/products/{product_id}/cities",
    response_model=ProductCitiesResponse,
)
def update_product_cities(
    product_id: UUID,
    payload: ProductCitiesUpdate,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
) -> ProductCitiesResponse:
    product = db.get(Product, product_id)
    if product is None:
        raise not_found("Product")
    cities = db.scalars(
        select(City)
        .where(City.id.in_(payload.city_ids))
        .order_by(City.created_at.desc(), City.id.desc())
    ).all()
    if len(cities) != len(payload.city_ids):
        raise HTTPException(status_code=422, detail="One or more selected cities do not exist")
    product.available_cities = cities
    write_audit(
        db,
        actor,
        "product.locations_updated",
        request,
        resource_id=product.id,
        metadata={"city_count": len(cities)},
    )
    db.commit()
    regions = {
        region.id: region.name
        for region in db.scalars(
            select(Region).where(Region.id.in_([city.region_id for city in cities]))
        ).all()
    }
    return ProductCitiesResponse(
        product_id=product.id,
        cities=[
            ProductCityResponse(
                id=city.id,
                name=city.name,
                region_id=city.region_id,
                region=regions[city.region_id],
            )
            for city in cities
        ],
    )
