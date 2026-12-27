from __future__ import annotations

import json
import logging
from datetime import UTC, date, datetime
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
from fastapi.exceptions import RequestValidationError
from pydantic import ValidationError
from sqlalchemy import case, func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload, selectinload

from app.api.v1.auth import require_government_admin
from app.api.v1.products import (
    APPROVAL_TRANSITIONS,
    get_active_category,
    get_importer,
    get_manufacturer,
    next_product_sequence_value,
    set_product_qr_status,
    write_audit,
)
from app.config import Settings, get_settings
from app.database import get_db
from app.models import (
    AuditLog,
    Importer,
    Manufacturer,
    Product,
    ProductApprovalHistory,
    ProductBatch,
    ProductCategory,
    ProductPrice,
    ProductQrCode,
    ProductRecall,
    ProductScan,
    ProductSerial,
    QualityInspection,
    RegistrationBatch,
    RegistrationBatchSample,
    User,
)
from app.product_images import (
    delete_media,
    delete_product_image,
    delete_product_image_if_unreferenced,
    media_exists,
    product_image_exists,
    read_media,
    read_product_image,
    store_product_image,
)
from app.qr_codes import (
    create_product_qr_print_pdf,
    create_verification_token,
    hash_verification_token,
    save_qr_image,
)
from app.registration_batch_status import (
    synchronize_registration_batch_status,
)
from app.schemas import (
    ProductReference,
    RegistrationBatchApprovalHistoryItem,
    RegistrationBatchApprovalResponse,
    RegistrationBatchCandidate,
    RegistrationBatchDetail,
    RegistrationBatchGenerateInput,
    RegistrationBatchInput,
    RegistrationBatchMasterSampleInput,
    RegistrationBatchMasterSampleResponse,
    RegistrationBatchProductInput,
    RegistrationBatchProductResponse,
    RegistrationBatchRejectRequest,
    RegistrationBatchResponse,
    RegistrationBatchSampleCreateInput,
    RegistrationBatchSelectedApprovalRequest,
    RegistrationBatchUpdate,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin/product-registration-batches", tags=["product registration batches"])
DbSession = Annotated[Session, Depends(get_db)]
GovernmentAdmin = Annotated[User, Depends(require_government_admin)]
AppSettings = Annotated[Settings, Depends(get_settings)]


def _batch_product_statement(batch_id: UUID):
    return (
        select(Product)
        .options(
            joinedload(Product.category),
            joinedload(Product.manufacturer),
            selectinload(Product.qr_code),
            selectinload(Product.batches),
            selectinload(Product.serials),
            selectinload(Product.prices),
        )
        .where(Product.registration_batch_id == batch_id)
        .order_by(Product.created_at, Product.id)
    )


def _product_printability_issues(
    product: Product,
    batch_id: UUID,
    settings: Settings,
    recalled_product_ids: set[UUID],
) -> list[str]:
    issues = []
    if product.registration_batch_id != batch_id:
        issues.append("product does not belong to this batch")
    if not product.name or not product.name.strip():
        issues.append("product name is missing")
    if not product.serial_number or not product.serial_number.strip():
        issues.append("serial number is missing")
    if product.approval_status != "APPROVED":
        issues.append(f"product is not approved (status: {product.approval_status})")
    if not product.is_active:
        issues.append("product is inactive")
    if product.id in recalled_product_ids:
        issues.append("product has an active recall")
    if not any(serial.serial_number == product.serial_number for serial in product.serials):
        issues.append("persistent serial record is missing")

    qr_code = product.qr_code
    if qr_code is None:
        issues.append("stored QR identity is missing")
    else:
        token_hash = qr_code.token_hash or ""
        if len(token_hash) != 64 or any(character not in "0123456789abcdef" for character in token_hash):
            issues.append("stored QR identity is invalid")
        if qr_code.qr_revoked_at is not None:
            issues.append("stored QR identity has been revoked")
        if not qr_code.qr_active:
            issues.append("stored QR identity is inactive")

        linked_serials = [
            serial
            for serial in product.serials
            if serial.serial_number == product.serial_number
            and serial.qr_token_hash == qr_code.token_hash
            and serial.qr_image_path == qr_code.image_path
            and serial.qr_revoked_at is None
            and serial.qr_active
        ]
        if not linked_serials:
            issues.append("serial number is not linked to this active QR identity")
        try:
            qr_image_exists = media_exists(qr_code.image_path, settings)
        except ValueError:
            qr_image_exists = False
        if not qr_image_exists:
            issues.append("stored QR image is missing or invalid")
    return issues


def _batch_product_printability_issues(
    products: list[Product],
    batch_id: UUID,
    settings: Settings,
    recalled_product_ids: set[UUID],
) -> dict[UUID, list[str]]:
    issues_by_id = {
        product.id: _product_printability_issues(
            product, batch_id, settings, recalled_product_ids
        )
        for product in products
    }
    identity_values = (
        ("serial number", lambda product: product.serial_number),
        (
            "QR identity",
            lambda product: product.qr_code.token_hash if product.qr_code else None,
        ),
        (
            "QR image",
            lambda product: product.qr_code.image_path if product.qr_code else None,
        ),
    )
    for label, get_value in identity_values:
        seen: dict[str, list[UUID]] = {}
        for product in products:
            value = get_value(product)
            if value:
                seen.setdefault(value, []).append(product.id)
        for duplicate_ids in seen.values():
            if len(duplicate_ids) > 1:
                for product_id in duplicate_ids:
                    issues_by_id[product_id].append(
                        f"{label} is duplicated within this batch"
                    )
    return issues_by_id


def _product_response(
    product: Product,
    printability_issues: list[str],
    previously_printed_ids: set[str],
) -> RegistrationBatchProductResponse:
    inventory_batch = max(product.batches, key=lambda item: item.created_at, default=None)
    active_prices = [
        price
        for price in product.prices
        if price.price_type == "MAXIMUM_RETAIL" and price.status == "ACTIVE"
    ]
    price = max(
        active_prices,
        key=lambda item: (item.effective_from, item.created_at),
        default=None,
    )
    qr_code = product.qr_code
    return RegistrationBatchProductResponse(
        id=product.id,
        product_code=product.product_code,
        serial_number=product.serial_number,
        name=product.name,
        brand=product.brand,
        category=ProductReference(id=product.category.id, name=product.category.name),
        manufacturer=ProductReference(
            id=product.manufacturer.id, name=product.manufacturer.name
        ),
        country_of_origin=product.country_of_origin,
        description=product.description,
        image_url=f"/api/v1/admin/products/{product.id}/image" if product.image_path else None,
        primary_image_url=product.primary_image_url,
        secondary_image_url=product.secondary_image_url,
        approval_status=product.approval_status,
        is_active=product.is_active,
        qr_active=bool(qr_code and qr_code.qr_active),
        qr_revoked_at=qr_code.qr_revoked_at if qr_code else None,
        qr_generated=qr_code is not None,
        printable=not printability_issues,
        printability_issues=printability_issues,
        previously_printed=str(product.id) in previously_printed_ids,
        manufacturing_date=inventory_batch.manufacture_date if inventory_batch else None,
        expiry_date=inventory_batch.expiry_date if inventory_batch else None,
        quality_status=inventory_batch.quality_status if inventory_batch else None,
        quality_information=product.quality_information,
        product_quality=product.product_quality,
        max_allowed_selling_price=price.official_mrp if price else None,
        currency=price.currency if price else None,
        allowed_restrictions=product.allowed_restrictions,
        product_references=product.product_references,
        created_at=product.created_at,
    )


def _batch_counts(
    db: Session, batch_ids: list[UUID]
) -> dict[UUID, tuple[int, int, int, int, int, int, int, str | None]]:
    if not batch_ids:
        return {}
    rows = db.execute(
        select(
            Product.registration_batch_id,
            func.count(Product.id),
            func.sum(case((Product.approval_status == "APPROVED", 1), else_=0)),
            func.sum(case((Product.approval_status == "DRAFT", 1), else_=0)),
            func.sum(case((Product.approval_status == "PENDING_REVIEW", 1), else_=0)),
            func.sum(case((Product.approval_status == "REJECTED", 1), else_=0)),
            func.sum(case((Product.approval_status == "SUSPENDED", 1), else_=0)),
            func.sum(case((Product.approval_status == "RECALLED", 1), else_=0)),
        )
        .where(Product.registration_batch_id.in_(batch_ids))
        .group_by(Product.registration_batch_id)
    )
    count_values: dict[
        UUID, tuple[int, int, int, int, int, int, int, str | None]
    ] = {
        batch_id: (
            int(total or 0),
            int(approved or 0),
            int(draft or 0),
            int(pending or 0),
            int(rejected or 0),
            int(suspended or 0),
            int(recalled or 0),
            None,
        )
        for batch_id, total, approved, draft, pending, rejected, suspended, recalled in rows
    }
    ranked_products = (
        select(
            Product.registration_batch_id.label("batch_id"),
            Product.name.label("product_name"),
            func.row_number()
            .over(
                partition_by=Product.registration_batch_id,
                order_by=(Product.created_at, Product.id),
            )
            .label("position"),
        )
        .where(Product.registration_batch_id.in_(batch_ids))
        .subquery()
    )
    first_names = db.execute(
        select(ranked_products.c.batch_id, ranked_products.c.product_name).where(
            ranked_products.c.position == 1
        )
    ).all()
    for batch_id, product_name in first_names:
        values = count_values[batch_id]
        count_values[batch_id] = (*values[:7], product_name)
    return {
        batch_id: count_values.get(batch_id, (0, 0, 0, 0, 0, 0, 0, None))
        for batch_id in batch_ids
    }


def _batch_response(
    batch: RegistrationBatch,
    counts: dict[UUID, tuple[int, int, int, int, int, int, int, str | None]],
) -> RegistrationBatchResponse:
    generated, approved, draft, pending, rejected, suspended, recalled, product_name = counts.get(
        batch.id, (0, 0, 0, 0, 0, 0, 0, None)
    )
    sample_importer = batch.master_sample.importer if batch.master_sample else None
    return RegistrationBatchResponse(
        id=batch.id,
        batch_number=batch.batch_number,
        name=batch.name,
        product_name=batch.master_sample.name if batch.master_sample else product_name,
        importer_name=(sample_importer.name if sample_importer else batch.importer_name),
        submitted_by_user_id=batch.submitted_by_user_id,
        submitted_by_name=batch.submitted_by_name,
        category=ProductReference(id=batch.category.id, name=batch.category.name),
        manufacturer=ProductReference(
            id=batch.manufacturer.id, name=batch.manufacturer.name
        ),
        registration_date=batch.registration_date,
        notes=batch.notes,
        status=batch.status,
        total_quantity=batch.total_quantity,
        total_product_count=generated,
        generated_products=generated,
        approved_products=approved,
        draft_products=draft,
        pending_products=pending,
        rejected_products=rejected,
        suspended_products=suspended,
        recalled_products=recalled,
        master_product_name=batch.master_sample.name if batch.master_sample else None,
        created_by_username=batch.created_by.username,
        created_at=batch.created_at,
        updated_at=batch.updated_at,
    )


def _batch_query():
    return select(RegistrationBatch).options(
        joinedload(RegistrationBatch.category),
        joinedload(RegistrationBatch.manufacturer),
        joinedload(RegistrationBatch.created_by),
        joinedload(RegistrationBatch.master_sample).joinedload(
            RegistrationBatchSample.importer
        ),
    )


def _resolve_submitter(
    db: Session, user_id: UUID | None, actor: User
) -> tuple[UUID, str]:
    submitter = actor
    if user_id is not None:
        submitter = db.scalar(
            select(User)
            .options(joinedload(User.customer_profile))
            .where(User.id == user_id)
        )
        if submitter is None:
            raise HTTPException(status_code=404, detail="Submitted By user was not found")
    display_name = (
        submitter.customer_profile.display_name
        if submitter.customer_profile and submitter.customer_profile.display_name
        else submitter.username
    )
    return submitter.id, display_name[:180]


def _batch_detail_response(
    db: Session, batch: RegistrationBatch, settings: Settings
) -> RegistrationBatchDetail:
    batch = db.scalar(_batch_query().where(RegistrationBatch.id == batch.id))
    counts = _batch_counts(db, [batch.id])
    products = db.scalars(_batch_product_statement(batch.id)).unique().all()
    recalled_product_ids = _active_recall_product_ids(db, products)
    printability_issues = _batch_product_printability_issues(
        products, batch.id, settings, recalled_product_ids
    )
    previous_print_events = db.scalars(
        select(AuditLog.event_metadata).where(
            AuditLog.event_type == "product.registration_batch_qr_pdf_generated",
            AuditLog.resource_id == str(batch.id),
        )
    ).all()
    previously_printed_ids = {
        product_id
        for event_metadata in previous_print_events
        if isinstance(event_metadata, dict)
        for product_id in event_metadata.get("product_ids", [])
        if isinstance(product_id, str)
    }
    sample = batch.master_sample
    sample_importer = sample.importer if sample else None
    return RegistrationBatchDetail(
        **_batch_response(batch, counts).model_dump(),
        master_sample=(
            RegistrationBatchMasterSampleResponse(
                id=sample.id,
                name=sample.name,
                brand=sample.brand,
                country_of_origin=sample.country_of_origin,
                description=sample.description,
                image_url=f"/api/v1/admin/product-registration-batches/{batch.id}/sample-image",
                manufacturing_date=sample.manufacturing_date,
                expiry_date=sample.expiry_date,
                quality_information=sample.quality_information,
                product_quality=sample.product_quality,
                importer_id=sample.importer_id,
                importer_name=sample_importer.name if sample_importer else None,
                max_allowed_selling_price=sample.max_allowed_selling_price,
                currency=sample.currency,
                allowed_restrictions=sample.allowed_restrictions,
                product_references=sample.product_references,
                created_at=sample.created_at,
                updated_at=sample.updated_at,
            )
            if sample
            else None
        ),
        products=[
            _product_response(
                product,
                printability_issues[product.id],
                previously_printed_ids,
            )
            for product in products
        ],
    )


def _product_approval_issues(
    product: Product,
    settings: Settings,
    active_recall_ids: set[UUID],
    allowed_statuses: set[str],
) -> list[str]:
    issues = []
    if product.approval_status not in allowed_statuses:
        issues.append(f"status is {product.approval_status}, not eligible for this action")
    if not product.is_active:
        issues.append("product is inactive")
    if product.id in active_recall_ids or product.approval_status in {"SUSPENDED", "RECALLED"}:
        issues.append("product is suspended or recalled")
    if not product.name.strip():
        issues.append("product name is missing")
    if not product.brand or not product.brand.strip():
        issues.append("brand is missing")
    if not product.country_of_origin or not product.country_of_origin.strip():
        issues.append("country of origin is missing")
    if not product.category.is_active:
        issues.append("product category is inactive")
    if not product.manufacturer.is_active:
        issues.append("manufacturer is inactive")
    try:
        image_exists = bool(product.image_path) and product_image_exists(
            product.image_path, settings
        )
    except ValueError:
        image_exists = False
    if not image_exists:
        issues.append("product image is missing or invalid")
    qr_code = product.qr_code
    if qr_code is None:
        issues.append("stored product QR identity is missing")
    elif qr_code.qr_revoked_at is not None:
        issues.append("stored product QR identity has been revoked")
    else:
        try:
            qr_image_exists = media_exists(qr_code.image_path, settings)
        except ValueError:
            qr_image_exists = False
        if not qr_image_exists:
            issues.append("stored product QR image is missing or invalid")
    inventory_batch = max(product.batches, key=lambda item: item.created_at, default=None)
    if (
        inventory_batch
        and inventory_batch.manufacture_date
        and inventory_batch.expiry_date
        and inventory_batch.expiry_date < inventory_batch.manufacture_date
    ):
        issues.append("expiry date is earlier than the manufacturing date")
    return issues


def _load_locked_batch_products(db: Session, batch_id: UUID) -> list[Product]:
    return db.scalars(_batch_product_statement(batch_id).with_for_update(of=Product)).all()


def _active_recall_product_ids(db: Session, products: list[Product]) -> set[UUID]:
    product_ids = [product.id for product in products]
    if not product_ids:
        return set()
    return set(
        db.scalars(
            select(ProductRecall.product_id).where(
                ProductRecall.product_id.in_(product_ids),
                ProductRecall.status == "ACTIVE",
            )
        ).all()
    )


def _record_batch_action(
    db: Session,
    actor: User,
    request: Request,
    batch: RegistrationBatch,
    action: str,
    product_ids: list[UUID],
    reason: str | None = None,
) -> None:
    db.add(
        AuditLog(
            actor_user_id=actor.id,
            event_type=f"product.registration_batch_{action}",
            resource_type="registration_batch",
            resource_id=str(batch.id),
            event_metadata={
                "product_ids": [str(product_id) for product_id in product_ids],
                "reason": reason,
            },
            ip_address=request.client.host if request.client else None,
        )
    )


def _batch_product_action(
    db: Session,
    actor: User,
    request: Request,
    batch: RegistrationBatch,
    products: list[Product],
    action: str,
    note: str | None = None,
) -> None:
    now = datetime.now(UTC)
    for product in products:
        previous_status = product.approval_status
        next_status = APPROVAL_TRANSITIONS[action].get(previous_status)
        if next_status is None:
            raise HTTPException(
                status_code=409,
                detail=f"Cannot {action.lower()} product {product.product_code} in {previous_status} status",
            )
        product.approval_status = next_status
        activating = action in {"APPROVE", "PUBLISH"}
        set_product_qr_status(db, product.id, activating)
        serial_ids = (
            select(ProductSerial.id)
            .join(ProductBatch)
            .where(
                ProductBatch.product_id == product.id,
                ProductSerial.qr_revoked_at.is_(None),
            )
        )
        if activating:
            db.execute(
                update(ProductSerial)
                .where(ProductSerial.id.in_(serial_ids))
                .values(qr_active=True, qr_activated_at=now)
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
                previous_status=previous_status,
                new_status=next_status,
                note=note,
            )
        )
        write_audit(
            db,
            actor,
            f"product.{action.lower()}",
            request,
            product.id,
            {"registration_batch_id": str(batch.id)},
        )


def _batch_action_response(
    db: Session, batch_id: UUID, settings: Settings
) -> RegistrationBatchDetail:
    batch = db.scalar(_batch_query().where(RegistrationBatch.id == batch_id))
    if batch is None:
        raise HTTPException(status_code=404, detail="Registration batch not found")
    return _batch_detail_response(db, batch, settings)


def _next_unique_serial(db: Session) -> str:
    while True:
        serial_number = f"HP-{next_product_sequence_value(db, 'product_serial_seq')}"
        product_exists = db.scalar(
            select(Product.id).where(Product.serial_number == serial_number)
        )
        serial_exists = db.scalar(
            select(ProductSerial.id).where(ProductSerial.serial_number == serial_number)
        )
        if product_exists is None and serial_exists is None:
            return serial_number


def _new_unique_verification_token(db: Session) -> tuple[str, str]:
    while True:
        token = create_verification_token()
        token_hash = hash_verification_token(token)
        product_qr_exists = db.scalar(
            select(ProductQrCode.id).where(ProductQrCode.token_hash == token_hash)
        )
        package_qr_exists = db.scalar(
            select(ProductSerial.id).where(ProductSerial.qr_token_hash == token_hash)
        )
        if product_qr_exists is None and package_qr_exists is None:
            return token, token_hash


@router.get("/unassigned-products", response_model=list[RegistrationBatchCandidate])
def list_unassigned_products(
    db: DbSession,
    _: GovernmentAdmin,
    search: str | None = Query(default=None, max_length=180),
) -> list[RegistrationBatchCandidate]:
    statement = (
        select(Product)
        .join(ProductQrCode, ProductQrCode.product_id == Product.id)
        .options(
            joinedload(Product.category),
            joinedload(Product.manufacturer),
            joinedload(Product.qr_code),
        )
        .where(
            Product.registration_batch_id.is_(None),
            Product.is_active.is_(True),
            Product.image_path.is_not(None),
            ProductQrCode.qr_revoked_at.is_(None),
        )
        .order_by(Product.created_at.desc(), Product.id.desc())
        .limit(500)
    )
    if search and search.strip():
        term = f"%{search.strip()}%"
        statement = statement.where(
            or_(
                Product.name.ilike(term),
                Product.product_code.ilike(term),
                Product.serial_number.ilike(term),
                Product.brand.ilike(term),
            )
        )
    return [
        RegistrationBatchCandidate(
            id=product.id,
            product_code=product.product_code,
            serial_number=product.serial_number,
            name=product.name,
            brand=product.brand,
            category=ProductReference(
                id=product.category.id, name=product.category.name
            ),
            manufacturer=ProductReference(
                id=product.manufacturer.id, name=product.manufacturer.name
            ),
            approval_status=product.approval_status,
            qr_active=bool(product.qr_code and product.qr_code.qr_active),
        )
        for product in db.scalars(statement).unique()
    ]


@router.get("/generation-limits")
def get_batch_generation_limits(
    _: GovernmentAdmin,
    settings: AppSettings,
) -> dict[str, int]:
    return {"max_quantity": settings.max_batch_generation_quantity}


def _parse_sample_input(
    batch_json: str, master_sample_json: str
) -> tuple[RegistrationBatchSampleCreateInput, RegistrationBatchMasterSampleInput]:
    try:
        return (
            RegistrationBatchSampleCreateInput.model_validate_json(batch_json),
            RegistrationBatchMasterSampleInput.model_validate_json(master_sample_json),
        )
    except ValidationError as error:
        raise RequestValidationError(error.errors()) from error


@router.post("/sample", response_model=RegistrationBatchDetail, status_code=201)
async def create_registration_batch_sample(
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
    settings: AppSettings,
    batch_json: Annotated[str, Form()],
    master_sample_json: Annotated[str, Form()],
    sample_image: Annotated[UploadFile, File()],
) -> RegistrationBatchDetail:
    batch_input, sample_input = _parse_sample_input(batch_json, master_sample_json)
    batch_number = batch_input.batch_number.strip().upper()
    if batch_input.total_quantity > settings.max_batch_generation_quantity:
        raise HTTPException(
            status_code=422,
            detail=(
                "Quantity exceeds the configured batch generation limit of "
                f"{settings.max_batch_generation_quantity}"
            ),
        )
    get_active_category(db, batch_input.category_id)
    get_manufacturer(db, batch_input.manufacturer_id)
    if sample_input.importer_id is None:
        raise HTTPException(status_code=422, detail="Choose a registered importer")
    if sample_input.product_quality is None:
        raise HTTPException(status_code=422, detail="Choose a product quality")
    sample_importer = get_importer(db, sample_input.importer_id)
    if (
        batch_input.importer_name is not None
        and batch_input.importer_name != sample_importer.name
    ):
        raise HTTPException(
            status_code=422,
            detail="Importer Name must match the selected registered importer",
        )
    if db.scalar(
        select(RegistrationBatch.id).where(
            func.lower(RegistrationBatch.batch_number) == batch_number.lower()
        )
    ):
        raise HTTPException(status_code=409, detail="Batch number already exists")
    submitter_id, submitter_name = _resolve_submitter(
        db, batch_input.submitted_by_user_id, actor
    )

    image_path = None
    try:
        image_path = await store_product_image(sample_image, settings)
        batch = RegistrationBatch(
            batch_number=batch_number,
            name=batch_input.name or None,
            importer_name=sample_importer.name,
            submitted_by_user_id=submitter_id,
            submitted_by_name=submitter_name,
            category_id=batch_input.category_id,
            manufacturer_id=batch_input.manufacturer_id,
            registration_date=batch_input.registration_date,
            total_quantity=batch_input.total_quantity,
            notes=batch_input.notes or None,
            status="DRAFT",
            created_by_user_id=actor.id,
        )
        db.add(batch)
        db.flush()
        sample = RegistrationBatchSample(
            registration_batch_id=batch.id,
            name=sample_input.name,
            brand=sample_input.brand,
            country_of_origin=sample_input.country_of_origin,
            description=sample_input.description or None,
            image_path=image_path,
            manufacturing_date=sample_input.manufacturing_date,
            expiry_date=sample_input.expiry_date,
            quality_information=sample_input.quality_information or None,
            product_quality=sample_input.product_quality,
            importer_id=sample_importer.id if sample_importer else None,
            max_allowed_selling_price=sample_input.max_allowed_selling_price,
            currency=sample_input.currency.upper(),
            allowed_restrictions=sample_input.allowed_restrictions or None,
            product_references=sample_input.product_references or None,
        )
        db.add(sample)
        db.flush()
        db.add(
            AuditLog(
                actor_user_id=actor.id,
                event_type="product.registration_batch_sample_created",
                resource_type="registration_batch",
                resource_id=str(batch.id),
                event_metadata={"batch_number": batch.batch_number, "sample_id": str(sample.id)},
                ip_address=request.client.host if request.client else None,
            )
        )
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if image_path:
            delete_product_image(image_path, settings)
        error_text = str(error.orig).lower()
        if "unique" in error_text or "duplicate" in error_text:
            raise HTTPException(status_code=409, detail="Batch number already exists") from error
        raise
    except Exception:
        db.rollback()
        if image_path:
            delete_product_image(image_path, settings)
        logger.exception("Batch master sample creation failed")
        raise

    return _batch_detail_response(db, batch, settings)


@router.patch("/{batch_id}/sample", response_model=RegistrationBatchDetail)
async def update_registration_batch_sample(
    batch_id: UUID,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
    settings: AppSettings,
    master_sample_json: Annotated[str, Form()],
    batch_json: Annotated[str | None, Form()] = None,
    sample_image: Annotated[UploadFile | None, File()] = None,
) -> RegistrationBatchDetail:
    try:
        sample_input = RegistrationBatchMasterSampleInput.model_validate_json(
            master_sample_json
        )
    except ValidationError as error:
        raise RequestValidationError(error.errors()) from error
    batch_update_values = {}
    if batch_json is not None:
        try:
            batch_update = RegistrationBatchUpdate.model_validate_json(batch_json)
        except ValidationError as error:
            raise RequestValidationError(error.errors()) from error
        batch_update_values = batch_update.model_dump(exclude_unset=True)
        if not batch_update_values:
            raise HTTPException(
                status_code=422, detail="Provide at least one batch field to update"
            )
        if "status" in batch_update_values:
            raise HTTPException(
                status_code=409,
                detail="Batch status is derived from product approval statuses and cannot be set manually",
            )

    batch = db.scalar(
        select(RegistrationBatch)
        .where(RegistrationBatch.id == batch_id)
        .with_for_update()
    )
    if batch is None:
        raise HTTPException(status_code=404, detail="Registration batch not found")
    sample = db.scalar(
        select(RegistrationBatchSample)
        .where(RegistrationBatchSample.registration_batch_id == batch.id)
        .with_for_update()
    )
    if sample is None:
        raise HTTPException(status_code=404, detail="Batch master sample not found")
    if db.scalar(
        select(Product.id).where(Product.registration_batch_id == batch.id).limit(1)
    ):
        raise HTTPException(
            status_code=409,
            detail="The master sample cannot be edited after products are generated",
        )
    if "total_quantity" in batch_update_values:
        if batch_update_values["total_quantity"] is None:
            raise HTTPException(
                status_code=422, detail="Total Quantity must be a positive integer"
            )
        if batch_update_values["total_quantity"] > settings.max_batch_generation_quantity:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Quantity exceeds the configured batch generation limit of "
                    f"{settings.max_batch_generation_quantity}"
                ),
            )
    if (
        "importer_name" in batch_update_values
        and batch_update_values["importer_name"] is None
    ):
        raise HTTPException(status_code=422, detail="Importer Name is required")
    if "submitted_by_user_id" in batch_update_values:
        if batch_update_values["submitted_by_user_id"] is None:
            raise HTTPException(status_code=422, detail="Submitted By user is required")
        submitter_id, submitter_name = _resolve_submitter(
            db, batch_update_values["submitted_by_user_id"], actor
        )
        batch_update_values["submitted_by_user_id"] = submitter_id
        batch_update_values["submitted_by_name"] = submitter_name
    category_changed = (
        "category_id" in batch_update_values
        and batch_update_values["category_id"] != batch.category_id
    )
    manufacturer_changed = (
        "manufacturer_id" in batch_update_values
        and batch_update_values["manufacturer_id"] != batch.manufacturer_id
    )
    if category_changed:
        if batch_update_values["category_id"] is None:
            raise HTTPException(status_code=422, detail="Batch category cannot be empty")
        get_active_category(db, batch_update_values["category_id"])
    if manufacturer_changed:
        if batch_update_values["manufacturer_id"] is None:
            raise HTTPException(
                status_code=422, detail="Batch manufacturer cannot be empty"
            )
        get_manufacturer(db, batch_update_values["manufacturer_id"])
    new_image_path = None
    previous_image_path = sample.image_path
    selected_importer_id = sample_input.importer_id or sample.importer_id
    if selected_importer_id is None:
        raise HTTPException(status_code=422, detail="Choose a registered importer")
    selected_quality = (
        sample_input.product_quality
        if "product_quality" in sample_input.model_fields_set
        else sample.product_quality
    )
    if selected_quality is None:
        raise HTTPException(status_code=422, detail="Choose a product quality")
    importer = db.get(Importer, selected_importer_id) if selected_importer_id else None
    if sample_input.importer_id and sample_input.importer_id != sample.importer_id:
        importer = get_importer(db, sample_input.importer_id)
    if importer is None:
        raise HTTPException(status_code=422, detail="Choose a registered importer")
    if (
        "importer_name" in batch_update_values
        and batch_update_values["importer_name"] != importer.name
    ):
        raise HTTPException(
            status_code=422,
            detail="Importer Name must match the selected registered importer",
        )
    try:
        if sample_image is not None:
            new_image_path = await store_product_image(sample_image, settings)
            sample.image_path = new_image_path
        for field, value in batch_update_values.items():
            if field not in {"importer_name", "submitted_by_user_id"}:
                setattr(batch, field, value)
        if "submitted_by_user_id" in batch_update_values:
            batch.submitted_by_user_id = batch_update_values["submitted_by_user_id"]
            batch.submitted_by_name = batch_update_values["submitted_by_name"]
        batch.importer_name = importer.name
        sample.name = sample_input.name
        sample.brand = sample_input.brand
        sample.country_of_origin = sample_input.country_of_origin
        sample.description = sample_input.description or None
        sample.manufacturing_date = sample_input.manufacturing_date
        sample.expiry_date = sample_input.expiry_date
        if "product_quality" in sample_input.model_fields_set:
            sample.product_quality = sample_input.product_quality
        for field in (
            "quality_information",
            "allowed_restrictions",
            "product_references",
        ):
            if field in sample_input.model_fields_set:
                value = getattr(sample_input, field)
                setattr(sample, field, value or None)
        sample.importer_id = selected_importer_id
        sample.max_allowed_selling_price = sample_input.max_allowed_selling_price
        sample.currency = sample_input.currency.upper()
        db.add(
            AuditLog(
                actor_user_id=actor.id,
                event_type="product.registration_batch_sample_updated",
                resource_type="registration_batch",
                resource_id=str(batch.id),
                event_metadata={"sample_id": str(sample.id)},
                ip_address=request.client.host if request.client else None,
            )
        )
        if batch_update_values:
            db.add(
                AuditLog(
                    actor_user_id=actor.id,
                    event_type="product.registration_batch_updated",
                    resource_type="registration_batch",
                    resource_id=str(batch.id),
                    event_metadata={"fields": sorted(batch_update_values)},
                    ip_address=request.client.host if request.client else None,
                )
            )
        db.commit()
    except Exception:
        db.rollback()
        if new_image_path:
            delete_product_image(new_image_path, settings)
        logger.exception("Batch master sample update failed")
        raise

    if new_image_path:
        delete_product_image_if_unreferenced(db, previous_image_path, settings)
    return _batch_detail_response(db, batch, settings)


@router.post("/{batch_id}/generate", response_model=RegistrationBatchDetail)
def generate_registration_batch_products(
    batch_id: UUID,
    payload: RegistrationBatchGenerateInput,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
    settings: AppSettings,
) -> RegistrationBatchDetail:
    if payload.quantity > settings.max_batch_generation_quantity:
        raise HTTPException(
            status_code=422,
            detail=(
                "Quantity exceeds the configured batch generation limit of "
                f"{settings.max_batch_generation_quantity}"
            ),
        )
    batch = db.scalar(
        select(RegistrationBatch)
        .where(RegistrationBatch.id == batch_id)
        .with_for_update()
    )
    if batch is None:
        raise HTTPException(status_code=404, detail="Registration batch not found")
    sample = db.scalar(
        select(RegistrationBatchSample)
        .where(RegistrationBatchSample.registration_batch_id == batch.id)
        .with_for_update()
    )
    if sample is None:
        raise HTTPException(status_code=409, detail="Save a master sample before generation")
    if sample.product_quality is None:
        raise HTTPException(status_code=422, detail="Choose a product quality before generation")
    if sample.importer_id is None:
        raise HTTPException(status_code=422, detail="Choose a registered importer before generation")
    if batch.status != "DRAFT" or db.scalar(
        select(Product.id).where(Product.registration_batch_id == batch.id).limit(1)
    ):
        raise HTTPException(status_code=409, detail="Products have already been generated")
    if payload.quantity > batch.total_quantity:
        raise HTTPException(
            status_code=422,
            detail="Generation Count cannot exceed Batch Total Quantity",
        )
    qr_image_paths: list[str] = []
    now = datetime.now(UTC)
    try:
        for _ in range(payload.quantity):
            product_number = next_product_sequence_value(db, "product_code_seq")
            serial_number = _next_unique_serial(db)
            product = Product(
                name=sample.name,
                brand=sample.brand,
                category_id=batch.category_id,
                manufacturer_id=batch.manufacturer_id,
                country_of_origin=sample.country_of_origin,
                description=sample.description,
                product_code=f"HP-PRD-{product_number:06d}",
                serial_number=serial_number,
                created_by_user_id=actor.id,
                approval_status="DRAFT",
                image_path=sample.image_path,
                registration_batch_id=batch.id,
                source_sample_id=sample.id,
                quality_information=sample.quality_information,
                product_quality=sample.product_quality,
                importer_id=sample.importer_id,
                allowed_restrictions=sample.allowed_restrictions,
                product_references=sample.product_references,
            )
            db.add(product)
            db.flush()
            token, token_hash = _new_unique_verification_token(db)
            qr_image_path = save_qr_image(token, product.id, settings)
            qr_image_paths.append(qr_image_path)
            inventory_batch = ProductBatch(
                product_id=product.id,
                batch_code=batch.batch_number,
                manufacture_date=sample.manufacturing_date,
                expiry_date=sample.expiry_date,
                quantity=1,
                quality_status="PENDING",
                inspection_status="PENDING",
            )
            db.add(inventory_batch)
            db.flush()
            db.add_all(
                [
                    ProductQrCode(
                        product_id=product.id,
                        token_hash=token_hash,
                        image_path=qr_image_path,
                    ),
                    ProductSerial(
                        batch_id=inventory_batch.id,
                        serial_number=serial_number,
                        qr_token_hash=token_hash,
                        qr_image_path=qr_image_path,
                    ),
                    ProductScan(
                        product_id=product.id,
                        batch_id=inventory_batch.id,
                        result="NOT_APPROVED",
                        scan_type="SYSTEM_REGISTRATION",
                        token_hash=token_hash,
                    ),
                    ProductApprovalHistory(
                        product_id=product.id,
                        actor_user_id=actor.id,
                        action="CREATE",
                        previous_status="",
                        new_status="DRAFT",
                        note=f"Generated from master sample in batch {batch.batch_number}",
                    ),
                    QualityInspection(
                        product_id=product.id,
                        batch_id=inventory_batch.id,
                        inspector_user_id=actor.id,
                        result="PENDING",
                        notes=sample.quality_information,
                    ),
                ]
            )
            if sample.max_allowed_selling_price is not None:
                db.add(
                    ProductPrice(
                        product_id=product.id,
                        official_mrp=sample.max_allowed_selling_price,
                        currency=sample.currency,
                        effective_from=now,
                        price_type="MAXIMUM_RETAIL",
                        status="ACTIVE",
                        set_by_user_id=actor.id,
                        updated_by_user_id=actor.id,
                    )
                )
            write_audit(
                db,
                actor,
                "product.created",
                request,
                product.id,
                {
                    "registration_batch_id": str(batch.id),
                    "source_sample_id": str(sample.id),
                },
            )

        batch.status = "DRAFT"
        db.add(
            AuditLog(
                actor_user_id=actor.id,
                event_type="product.registration_batch_generated",
                resource_type="registration_batch",
                resource_id=str(batch.id),
                event_metadata={
                    "batch_number": batch.batch_number,
                    "sample_id": str(sample.id),
                    "quantity": payload.quantity,
                },
                ip_address=request.client.host if request.client else None,
            )
        )
        db.commit()
    except IntegrityError as error:
        db.rollback()
        for path in qr_image_paths:
            delete_media(path, settings)
        error_text = str(error.orig).lower()
        if "unique" in error_text or "duplicate" in error_text:
            raise HTTPException(
                status_code=409, detail="Generated product identifiers already exist"
            ) from error
        raise
    except Exception:
        db.rollback()
        for path in qr_image_paths:
            delete_media(path, settings)
        logger.exception("Batch product generation failed")
        raise
    return _batch_detail_response(db, batch, settings)


@router.get("/{batch_id}/sample-image")
def get_registration_batch_sample_image(
    batch_id: UUID,
    db: DbSession,
    _: GovernmentAdmin,
    settings: AppSettings,
) -> Response:
    sample = db.scalar(
        select(RegistrationBatchSample).where(
            RegistrationBatchSample.registration_batch_id == batch_id
        )
    )
    if sample is None:
        raise HTTPException(status_code=404, detail="Batch master sample image not found")
    try:
        stored_image = read_product_image(sample.image_path, settings)
    except ValueError as error:
        raise HTTPException(status_code=409, detail="The master sample image path is invalid") from error
    if stored_image is None:
        raise HTTPException(status_code=404, detail="Batch master sample image is missing")
    return Response(
        stored_image.content,
        media_type=stored_image.content_type,
        headers={"Cache-Control": "private, no-store"},
    )


@router.post("", response_model=RegistrationBatchDetail, status_code=201)
async def create_registration_batch(
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
    settings: AppSettings,
    batch_json: Annotated[str, Form()],
    products_json: Annotated[str, Form()],
    files: Annotated[list[UploadFile] | None, File()] = None,
) -> RegistrationBatchDetail:
    try:
        batch_input = RegistrationBatchInput.model_validate_json(batch_json)
        product_values = json.loads(products_json)
        if not isinstance(product_values, list):
            raise HTTPException(status_code=422, detail="Products must be a JSON array")
        product_inputs = [
            RegistrationBatchProductInput.model_validate(item) for item in product_values
        ]
    except ValidationError as error:
        raise RequestValidationError(error.errors()) from error
    except json.JSONDecodeError as error:
        raise HTTPException(status_code=422, detail="Invalid batch registration JSON") from error

    if not product_inputs or len(product_inputs) > 500:
        raise HTTPException(
            status_code=422, detail="A batch must contain between 1 and 500 products"
        )
    batch_total_quantity = batch_input.total_quantity or len(product_inputs)
    if batch_total_quantity != len(product_inputs):
        raise HTTPException(
            status_code=422,
            detail="Total Quantity must match the number of submitted products",
        )
    if batch_total_quantity > settings.max_batch_generation_quantity:
        raise HTTPException(
            status_code=422,
            detail=(
                "Quantity exceeds the configured batch generation limit of "
                f"{settings.max_batch_generation_quantity}"
            ),
        )
    if not batch_input.importer_name:
        raise HTTPException(status_code=422, detail="Importer Name is required")
    existing_ids = [
        item.existing_product_id
        for item in product_inputs
        if item.existing_product_id is not None
    ]
    if len(set(existing_ids)) != len(existing_ids):
        raise HTTPException(status_code=409, detail="The same existing product was selected more than once")
    new_product_inputs = [
        item for item in product_inputs if item.existing_product_id is None
    ]
    uploads = files or []
    if len(uploads) != len(new_product_inputs):
        raise HTTPException(
            status_code=422,
            detail="Upload exactly one product image for every new product",
        )

    batch_number = batch_input.batch_number.strip().upper()
    batch_input.batch_number = batch_number
    get_active_category(db, batch_input.category_id)
    get_manufacturer(db, batch_input.manufacturer_id)
    submitter_id, submitter_name = _resolve_submitter(
        db, batch_input.submitted_by_user_id, actor
    )
    duplicate_batch = db.scalar(
        select(RegistrationBatch.id).where(
            func.lower(RegistrationBatch.batch_number) == batch_number.lower()
        )
    )
    if duplicate_batch is not None:
        raise HTTPException(status_code=409, detail="Batch number already exists")

    existing_products: dict[UUID, Product] = {}
    if existing_ids:
        existing_products = {
            product.id: product
            for product in db.scalars(
                select(Product)
                .options(
                    joinedload(Product.category),
                    joinedload(Product.manufacturer),
                    joinedload(Product.qr_code),
                )
                .where(Product.id.in_(existing_ids))
                .with_for_update()
            )
        }
        if len(existing_products) != len(existing_ids):
            raise HTTPException(status_code=404, detail="One or more selected products were not found")
        if any(product.registration_batch_id is not None for product in existing_products.values()):
            raise HTTPException(
                status_code=409, detail="A selected product already belongs to a registration batch"
            )
        if any(not product.is_active for product in existing_products.values()):
            raise HTTPException(status_code=409, detail="Archived products cannot be added to a batch")
        if any(product.image_path is None for product in existing_products.values()):
            raise HTTPException(status_code=409, detail="Every existing product must have an image")
        if any(
            product.qr_code is None or product.qr_code.qr_revoked_at is not None
            for product in existing_products.values()
        ):
            raise HTTPException(
                status_code=409, detail="Every existing product must have a non-revoked QR code"
            )

    signatures: set[tuple[str, str, UUID, UUID]] = set()
    for product_input in product_inputs:
        if product_input.existing_product_id:
            product = existing_products[product_input.existing_product_id]
            category_id, manufacturer_id = product.category_id, product.manufacturer_id
            name, brand = product.name, product.brand or ""
        else:
            category_id = product_input.category_id or batch_input.category_id
            manufacturer_id = product_input.manufacturer_id or batch_input.manufacturer_id
            name, brand = product_input.name or "", product_input.brand or ""
            get_active_category(db, category_id)
            get_manufacturer(db, manufacturer_id)
        signature = (name.strip().casefold(), brand.strip().casefold(), category_id, manufacturer_id)
        if signature in signatures:
            raise HTTPException(status_code=409, detail="Duplicate products were included in this batch")
        signatures.add(signature)
        if product_input.existing_product_id is None:
            duplicate_product = db.scalar(
                select(Product.id).where(
                    func.lower(Product.name) == name.strip().lower(),
                    func.lower(func.coalesce(Product.brand, "")) == brand.strip().lower(),
                    Product.category_id == category_id,
                    Product.manufacturer_id == manufacturer_id,
                )
            )
            if duplicate_product is not None:
                raise HTTPException(
                    status_code=409,
                    detail=f"A product matching '{name.strip()}' is already registered",
                )

    saved_paths: list[str] = []
    stored_image_paths: list[str] = []
    try:
        for upload in uploads:
            image_path = await store_product_image(upload, settings)
            stored_image_paths.append(image_path)

        batch = RegistrationBatch(
            batch_number=batch_input.batch_number,
            name=batch_input.name or None,
            importer_name=batch_input.importer_name,
            submitted_by_user_id=submitter_id,
            submitted_by_name=submitter_name,
            category_id=batch_input.category_id,
            manufacturer_id=batch_input.manufacturer_id,
            registration_date=batch_input.registration_date,
            total_quantity=batch_total_quantity,
            notes=batch_input.notes or None,
            status="DRAFT",
            created_by_user_id=actor.id,
        )
        db.add(batch)
        db.flush()

        image_index = 0
        new_products: list[Product] = []
        now = datetime.now(UTC)
        for product_input in product_inputs:
            if product_input.existing_product_id:
                product = existing_products[product_input.existing_product_id]
                product.registration_batch_id = batch.id
                continue

            category_id = product_input.category_id or batch_input.category_id
            manufacturer_id = product_input.manufacturer_id or batch_input.manufacturer_id
            product_number = next_product_sequence_value(db, "product_code_seq")
            serial_number = _next_unique_serial(db)
            image_path = stored_image_paths[image_index]
            image_index += 1
            product = Product(
                name=product_input.name or "",
                brand=product_input.brand or "",
                category_id=category_id,
                manufacturer_id=manufacturer_id,
                country_of_origin=product_input.country_of_origin,
                description=product_input.description or None,
                product_code=f"HP-PRD-{product_number:06d}",
                serial_number=serial_number,
                created_by_user_id=actor.id,
                approval_status="DRAFT",
                image_path=image_path,
                registration_batch_id=batch.id,
                quality_information=product_input.quality_information or None,
                allowed_restrictions=product_input.allowed_restrictions or None,
                product_references=product_input.product_references or None,
            )
            db.add(product)
            db.flush()
            token, token_hash = _new_unique_verification_token(db)
            qr_image_path = save_qr_image(token, product.id, settings)
            saved_paths.append(qr_image_path)
            inventory_batch = ProductBatch(
                product_id=product.id,
                batch_code=batch.batch_number,
                manufacture_date=product_input.manufacturing_date,
                expiry_date=product_input.expiry_date,
                quantity=1,
                quality_status="PENDING",
                inspection_status="PENDING",
            )
            db.add(inventory_batch)
            db.flush()
            db.add_all(
                [
                    ProductQrCode(
                        product_id=product.id,
                        token_hash=token_hash,
                        image_path=qr_image_path,
                    ),
                    ProductSerial(
                        batch_id=inventory_batch.id,
                        serial_number=serial_number,
                        qr_token_hash=token_hash,
                        qr_image_path=qr_image_path,
                    ),
                    ProductScan(
                        product_id=product.id,
                        batch_id=inventory_batch.id,
                        result="NOT_APPROVED",
                        scan_type="SYSTEM_REGISTRATION",
                        token_hash=token_hash,
                    ),
                    ProductApprovalHistory(
                        product_id=product.id,
                        actor_user_id=actor.id,
                        action="CREATE",
                        previous_status="",
                        new_status="DRAFT",
                        note=f"Product registered in batch {batch.batch_number}",
                    ),
                    QualityInspection(
                        product_id=product.id,
                        batch_id=inventory_batch.id,
                        inspector_user_id=actor.id,
                        result="PENDING",
                        notes=product_input.quality_information or None,
                    ),
                ]
            )
            if product_input.max_allowed_selling_price is not None:
                db.add(
                    ProductPrice(
                        product_id=product.id,
                        official_mrp=product_input.max_allowed_selling_price,
                        currency=product_input.currency.upper(),
                        effective_from=now,
                        price_type="MAXIMUM_RETAIL",
                        status="ACTIVE",
                        set_by_user_id=actor.id,
                        updated_by_user_id=actor.id,
                    )
                )
            write_audit(
                db,
                actor,
                "product.created",
                request,
                product.id,
                {"registration_batch_id": str(batch.id)},
            )
            new_products.append(product)

        synchronize_registration_batch_status(db, batch.id)
        db.add(
            AuditLog(
                actor_user_id=actor.id,
                event_type="product.registration_batch_created",
                resource_type="registration_batch",
                resource_id=str(batch.id),
                event_metadata={
                    "batch_number": batch.batch_number,
                    "product_count": len(product_inputs),
                    "new_product_count": len(new_products),
                    "existing_product_count": len(existing_ids),
                },
                ip_address=request.client.host if request.client else None,
            )
        )
        db.commit()
    except IntegrityError as error:
        db.rollback()
        for path in saved_paths:
            delete_media(path, settings)
        for image_path in stored_image_paths:
            delete_product_image(image_path, settings)
        error_text = str(error.orig).lower()
        if "unique" in error_text or "duplicate" in error_text:
            raise HTTPException(
                status_code=409,
                detail="Batch number or generated product identifiers already exist",
            ) from error
        raise
    except Exception:
        db.rollback()
        for path in saved_paths:
            delete_media(path, settings)
        for image_path in stored_image_paths:
            delete_product_image(image_path, settings)
        logger.exception("Product registration batch failed")
        raise

    return _batch_detail_response(db, batch, settings)


@router.get("", response_model=list[RegistrationBatchResponse])
def list_registration_batches(
    db: DbSession,
    _: GovernmentAdmin,
    search: str | None = Query(default=None, max_length=180),
    manufacturer_id: UUID | None = None,
    category_id: UUID | None = None,
    importer_name: str | None = Query(default=None, max_length=180),
    submitted_by: str | None = Query(default=None, max_length=180),
    registration_date_from: date | None = None,
    registration_date_to: date | None = None,
    status_filter: str | None = Query(
        default=None,
        alias="status",
        pattern=(
            r"^(DRAFT|PENDING_REVIEW|APPROVED|PARTIALLY_APPROVED|REJECTED|"
            r"SUSPENDED|RECALLED|CLOSED)$"
        ),
    ),
) -> list[RegistrationBatchResponse]:
    statement = _batch_query()
    if manufacturer_id:
        statement = statement.where(RegistrationBatch.manufacturer_id == manufacturer_id)
    if category_id:
        statement = statement.where(RegistrationBatch.category_id == category_id)
    if importer_name and importer_name.strip():
        pattern = f"%{importer_name.strip()}%"
        statement = statement.where(
            or_(
                RegistrationBatch.importer_name.ilike(pattern),
                RegistrationBatch.master_sample.has(
                    RegistrationBatchSample.importer.has(Importer.name.ilike(pattern))
                ),
            )
        )
    if submitted_by and submitted_by.strip():
        statement = statement.where(
            RegistrationBatch.submitted_by_name.ilike(f"%{submitted_by.strip()}%")
        )
    if registration_date_from:
        statement = statement.where(RegistrationBatch.registration_date >= registration_date_from)
    if registration_date_to:
        statement = statement.where(RegistrationBatch.registration_date <= registration_date_to)
    if status_filter:
        statement = statement.where(RegistrationBatch.status == status_filter)
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        statement = (
            statement.join(ProductCategory, ProductCategory.id == RegistrationBatch.category_id)
            .join(Manufacturer, Manufacturer.id == RegistrationBatch.manufacturer_id)
            .where(
                or_(
                    RegistrationBatch.batch_number.ilike(pattern),
                    RegistrationBatch.name.ilike(pattern),
                    RegistrationBatch.importer_name.ilike(pattern),
                    RegistrationBatch.master_sample.has(
                        RegistrationBatchSample.importer.has(Importer.name.ilike(pattern))
                    ),
                    RegistrationBatch.submitted_by_name.ilike(pattern),
                    Manufacturer.name.ilike(pattern),
                    ProductCategory.name.ilike(pattern),
                    RegistrationBatch.master_sample.has(
                        RegistrationBatchSample.name.ilike(pattern)
                    ),
                    select(Product.id)
                    .where(
                        Product.registration_batch_id == RegistrationBatch.id,
                        Product.name.ilike(pattern),
                    )
                    .exists(),
                )
            )
        )
    batches = db.scalars(
        statement.order_by(
            RegistrationBatch.registration_date.desc(),
            RegistrationBatch.created_at.desc(),
            RegistrationBatch.id.desc(),
        )
    ).unique().all()
    counts = _batch_counts(db, [batch.id for batch in batches])
    return [_batch_response(batch, counts) for batch in batches]


@router.get("/{batch_id}", response_model=RegistrationBatchDetail)
def get_registration_batch(
    batch_id: UUID,
    db: DbSession,
    _: GovernmentAdmin,
    settings: AppSettings,
) -> RegistrationBatchDetail:
    batch = db.scalar(_batch_query().where(RegistrationBatch.id == batch_id))
    if batch is None:
        raise HTTPException(status_code=404, detail="Registration batch not found")
    return _batch_detail_response(db, batch, settings)


@router.get(
    "/{batch_id}/approval-history",
    response_model=list[RegistrationBatchApprovalHistoryItem],
)
def get_registration_batch_approval_history(
    batch_id: UUID,
    db: DbSession,
    _: GovernmentAdmin,
) -> list[RegistrationBatchApprovalHistoryItem]:
    if db.get(RegistrationBatch, batch_id) is None:
        raise HTTPException(status_code=404, detail="Registration batch not found")
    rows = db.execute(
        select(ProductApprovalHistory, Product, User.username)
        .join(Product, Product.id == ProductApprovalHistory.product_id)
        .outerjoin(User, User.id == ProductApprovalHistory.actor_user_id)
        .where(Product.registration_batch_id == batch_id)
        .order_by(ProductApprovalHistory.created_at.desc(), ProductApprovalHistory.id.desc())
    ).all()
    return [
        RegistrationBatchApprovalHistoryItem(
            id=history.id,
            product_id=product.id,
            product_code=product.product_code,
            product_name=product.name,
            action=history.action,
            previous_status=history.previous_status,
            new_status=history.new_status,
            actor_username=actor_username,
            note=history.note,
            created_at=history.created_at,
        )
        for history, product, actor_username in rows
    ]


@router.post("/{batch_id}/submit", response_model=RegistrationBatchDetail)
def submit_registration_batch_for_review(
    batch_id: UUID,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
    settings: AppSettings,
) -> RegistrationBatchDetail:
    batch = db.scalar(
        select(RegistrationBatch).where(RegistrationBatch.id == batch_id).with_for_update()
    )
    if batch is None:
        raise HTTPException(status_code=404, detail="Registration batch not found")
    products = _load_locked_batch_products(db, batch.id)
    candidates = [
        product for product in products if product.approval_status in {"DRAFT", "REJECTED"}
    ]
    if not candidates:
        raise HTTPException(status_code=409, detail="This batch has no products to submit")
    recall_ids = _active_recall_product_ids(db, candidates)
    issues = {
        product.id: _product_approval_issues(
            product, settings, recall_ids, {"DRAFT", "REJECTED"}
        )
        for product in candidates
    }
    failures = [
        f"{product.product_code}: {', '.join(issues[product.id])}"
        for product in candidates
        if issues[product.id]
    ]
    if failures:
        raise HTTPException(
            status_code=409,
            detail="Batch submission blocked: " + "; ".join(failures),
        )
    _batch_product_action(db, actor, request, batch, candidates, "SUBMIT")
    synchronize_registration_batch_status(db, batch.id)
    _record_batch_action(
        db, actor, request, batch, "submitted", [product.id for product in candidates]
    )
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    return _batch_action_response(db, batch.id, settings)


@router.post("/{batch_id}/approve", response_model=RegistrationBatchApprovalResponse)
def approve_registration_batch(
    batch_id: UUID,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
    settings: AppSettings,
) -> RegistrationBatchApprovalResponse:
    batch = db.scalar(
        select(RegistrationBatch).where(RegistrationBatch.id == batch_id).with_for_update()
    )
    if batch is None:
        raise HTTPException(status_code=404, detail="Registration batch not found")
    products = _load_locked_batch_products(db, batch.id)
    if not products:
        raise HTTPException(status_code=409, detail="This batch has no generated products")
    pending_products = [
        product for product in products if product.approval_status == "PENDING_REVIEW"
    ]
    approved_count = sum(product.approval_status == "APPROVED" for product in products)
    draft_count = sum(product.approval_status == "DRAFT" for product in products)
    rejected_count = sum(product.approval_status == "REJECTED" for product in products)
    suspended_count = sum(product.approval_status == "SUSPENDED" for product in products)
    recalled_count = sum(product.approval_status == "RECALLED" for product in products)

    if not pending_products:
        synchronize_registration_batch_status(db, batch.id)
        if approved_count == len(products):
            message = "This batch is already fully approved."
        else:
            reasons = []
            if draft_count:
                reasons.append("Draft products must first be submitted for review.")
            if rejected_count:
                reasons.append("Rejected products must be resubmitted for review.")
            if suspended_count or recalled_count:
                reasons.append("Suspended and recalled products are not eligible for approval.")
            if approved_count:
                reasons.append("Already-approved products were left unchanged.")
            message = " ".join(reasons) or "This batch has no pending-review products."
        try:
            db.commit()
        except Exception:
            db.rollback()
            raise
        detail = _batch_action_response(db, batch.id, settings)
        return RegistrationBatchApprovalResponse(
            **detail.model_dump(),
            approval_message=message,
        )

    recall_ids = _active_recall_product_ids(db, pending_products)
    issues = {
        product.id: _product_approval_issues(
            product, settings, recall_ids, {"PENDING_REVIEW"}
        )
        for product in pending_products
    }
    failures = [
        f"{product.product_code}: {', '.join(issues[product.id])}"
        for product in pending_products
        if issues[product.id]
    ]
    if failures:
        raise HTTPException(
            status_code=409,
            detail="Batch approval blocked; no products were changed: " + "; ".join(failures),
        )
    _batch_product_action(db, actor, request, batch, pending_products, "APPROVE")
    synchronize_registration_batch_status(db, batch.id)
    _record_batch_action(
        db,
        actor,
        request,
        batch,
        "approved",
        [product.id for product in pending_products],
    )
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    detail = _batch_action_response(db, batch.id, settings)
    message_parts = [
        (
            f"Approved {len(pending_products)} pending-review product"
            f"{'s' if len(pending_products) != 1 else ''}."
        )
    ]
    if approved_count:
        message_parts.append(
            f"{approved_count} already-approved product"
            f"{'s were' if approved_count != 1 else ' was'} left unchanged."
        )
    if draft_count:
        message_parts.append("Draft products must first be submitted for review.")
    if rejected_count:
        message_parts.append("Rejected products must be resubmitted for review.")
    if suspended_count or recalled_count:
        message_parts.append("Suspended and recalled products were left unchanged.")
    return RegistrationBatchApprovalResponse(
        **detail.model_dump(),
        approval_message=" ".join(message_parts),
    )


@router.post("/{batch_id}/approve-selected", response_model=RegistrationBatchDetail)
def approve_selected_registration_batch_products(
    batch_id: UUID,
    payload: RegistrationBatchSelectedApprovalRequest,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
    settings: AppSettings,
) -> RegistrationBatchDetail:
    batch = db.scalar(
        select(RegistrationBatch).where(RegistrationBatch.id == batch_id).with_for_update()
    )
    if batch is None:
        raise HTTPException(status_code=404, detail="Registration batch not found")
    all_products = _load_locked_batch_products(db, batch.id)
    products_by_id = {product.id: product for product in all_products}
    missing_ids = [product_id for product_id in payload.product_ids if product_id not in products_by_id]
    if missing_ids:
        raise HTTPException(
            status_code=409,
            detail="Selected products are not part of this batch: "
            + ", ".join(str(product_id) for product_id in missing_ids),
        )
    products = [products_by_id[product_id] for product_id in payload.product_ids]
    recall_ids = _active_recall_product_ids(db, products)
    issues = {
        product.id: _product_approval_issues(
            product, settings, recall_ids, {"PENDING_REVIEW"}
        )
        for product in products
    }
    failures = [
        f"{product.product_code}: {', '.join(issues[product.id])}"
        for product in products
        if issues[product.id]
    ]
    if failures:
        raise HTTPException(
            status_code=409,
            detail="Selected-product approval blocked; no products were changed: "
            + "; ".join(failures),
        )
    _batch_product_action(db, actor, request, batch, products, "APPROVE")
    synchronize_registration_batch_status(db, batch.id)
    _record_batch_action(
        db, actor, request, batch, "selected_products_approved", payload.product_ids
    )
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    return _batch_action_response(db, batch.id, settings)


@router.post("/{batch_id}/reject", response_model=RegistrationBatchDetail)
def reject_registration_batch(
    batch_id: UUID,
    payload: RegistrationBatchRejectRequest,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
    settings: AppSettings,
) -> RegistrationBatchDetail:
    batch = db.scalar(
        select(RegistrationBatch).where(RegistrationBatch.id == batch_id).with_for_update()
    )
    if batch is None:
        raise HTTPException(status_code=404, detail="Registration batch not found")
    products = _load_locked_batch_products(db, batch.id)
    candidates = [product for product in products if product.approval_status == "PENDING_REVIEW"]
    if not candidates:
        raise HTTPException(status_code=409, detail="This batch has no pending products to reject")
    _batch_product_action(db, actor, request, batch, candidates, "REJECT", payload.reason)
    synchronize_registration_batch_status(db, batch.id)
    _record_batch_action(
        db,
        actor,
        request,
        batch,
        "rejected",
        [product.id for product in candidates],
        payload.reason,
    )
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise
    return _batch_action_response(db, batch.id, settings)


@router.patch("/{batch_id}", response_model=RegistrationBatchResponse)
def update_registration_batch(
    batch_id: UUID,
    payload: RegistrationBatchUpdate,
    request: Request,
    db: DbSession,
    actor: GovernmentAdmin,
    settings: AppSettings,
) -> RegistrationBatchResponse:
    batch = db.scalar(
        select(RegistrationBatch)
        .where(RegistrationBatch.id == batch_id)
        .with_for_update()
    )
    if batch is None:
        raise HTTPException(status_code=404, detail="Registration batch not found")
    values = payload.model_dump(exclude_unset=True)
    if not values:
        raise HTTPException(status_code=422, detail="Provide at least one batch field to update")
    if "status" in values:
        raise HTTPException(
            status_code=409,
            detail="Batch status is derived from product approval statuses and cannot be set manually",
        )
    if "importer_name" in values and values["importer_name"] is None:
        raise HTTPException(status_code=422, detail="Importer Name is required")
    if "importer_name" in values:
        sample = db.scalar(
            select(RegistrationBatchSample).where(
                RegistrationBatchSample.registration_batch_id == batch.id
            )
        )
        if sample and sample.importer_id:
            importer = db.get(Importer, sample.importer_id)
            if importer is not None and values["importer_name"] != importer.name:
                raise HTTPException(
                    status_code=422,
                    detail="Importer Name is determined by the selected master-sample importer",
                )
            if importer is not None:
                values["importer_name"] = importer.name
    if "total_quantity" in values:
        if values["total_quantity"] is None:
            raise HTTPException(
                status_code=422, detail="Total Quantity must be a positive integer"
            )
        if values["total_quantity"] > settings.max_batch_generation_quantity:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Quantity exceeds the configured batch generation limit of "
                    f"{settings.max_batch_generation_quantity}"
                ),
            )
        if db.scalar(
            select(Product.id)
            .where(Product.registration_batch_id == batch.id)
            .limit(1)
        ):
            raise HTTPException(
                status_code=409,
                detail="Batch quantity cannot change after product generation",
            )
    if "submitted_by_user_id" in values:
        if values["submitted_by_user_id"] is None:
            raise HTTPException(status_code=422, detail="Submitted By user is required")
        submitter_id, submitter_name = _resolve_submitter(
            db, values["submitted_by_user_id"], actor
        )
        values["submitted_by_user_id"] = submitter_id
        values["submitted_by_name"] = submitter_name
    category_changed = (
        "category_id" in values and values["category_id"] != batch.category_id
    )
    manufacturer_changed = (
        "manufacturer_id" in values
        and values["manufacturer_id"] != batch.manufacturer_id
    )
    if (
        (category_changed or manufacturer_changed)
        and db.scalar(
            select(Product.id)
            .where(Product.registration_batch_id == batch.id)
            .limit(1)
        )
    ):
        raise HTTPException(
            status_code=409,
            detail="Batch category and manufacturer cannot change after product generation",
        )
    if category_changed:
        if values["category_id"] is None:
            raise HTTPException(status_code=422, detail="Batch category cannot be empty")
        get_active_category(db, values["category_id"])
    if manufacturer_changed:
        if values["manufacturer_id"] is None:
            raise HTTPException(status_code=422, detail="Batch manufacturer cannot be empty")
        get_manufacturer(db, values["manufacturer_id"])
    for field, value in values.items():
        setattr(batch, field, value)
    db.add(
        AuditLog(
            actor_user_id=actor.id,
            event_type="product.registration_batch_updated",
            resource_type="registration_batch",
            resource_id=str(batch.id),
            event_metadata={"fields": sorted(values)},
            ip_address=request.client.host if request.client else None,
        )
    )
    db.commit()
    batch = db.scalar(_batch_query().where(RegistrationBatch.id == batch_id))
    return _batch_response(batch, _batch_counts(db, [batch.id]))


@router.get("/{batch_id}/qr-labels.pdf")
def download_registration_batch_qr_pdf(
    batch_id: UUID,
    db: DbSession,
    actor: GovernmentAdmin,
    settings: AppSettings,
    request: Request,
    product_ids: Annotated[list[UUID] | None, Query()] = None,
) -> Response:
    batch = db.get(RegistrationBatch, batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Registration batch not found")
    requested_ids = [str(product_id) for product_id in product_ids or []]
    attempt = {
        "product_ids": requested_ids,
        "label_count": len(product_ids) if product_ids is not None else 0,
        "page_count": ((len(product_ids) + 11) // 12) if product_ids else 0,
    }

    def fail(status_code: int, detail: str) -> None:
        db.rollback()
        db.add(
            AuditLog(
                actor_user_id=actor.id,
                event_type="product.registration_batch_qr_pdf_generation_failed",
                resource_type="registration_batch",
                resource_id=str(batch_id),
                event_metadata={
                    "operation_status": "FAILED",
                    **attempt,
                    "error": detail[:2000],
                },
                ip_address=request.client.host if request.client else None,
            )
        )
        db.commit()
        raise HTTPException(status_code=status_code, detail=detail)

    if product_ids is not None and (
        not product_ids or len(set(product_ids)) != len(product_ids)
    ):
        fail(422, "Select each product once before generating the PDF")

    statement = (
        select(Product)
        .options(
            selectinload(Product.qr_code),
            selectinload(Product.batches),
            selectinload(Product.serials),
        )
        .where(Product.registration_batch_id == batch.id)
        .order_by(Product.created_at, Product.id)
    )
    batch_products = db.scalars(statement).unique().all()
    found_ids = {product.id for product in batch_products}
    selected_ids = set(product_ids) if product_ids is not None else None
    if selected_ids is not None and not selected_ids.issubset(found_ids):
        unknown_ids = [str(product_id) for product_id in product_ids if product_id not in found_ids]
        fail(
            409,
            "Selected product does not exist in this batch: " + ", ".join(unknown_ids),
        )
    products = (
        [product for product in batch_products if product.id in selected_ids]
        if selected_ids is not None
        else batch_products
    )
    attempt["product_ids"] = [str(product.id) for product in products]
    attempt["label_count"] = len(products)
    attempt["page_count"] = (len(products) + 11) // 12
    if not products:
        fail(409, "This batch has no products to print")

    all_recalled_ids = _active_recall_product_ids(db, batch_products)
    all_issues_by_id = _batch_product_printability_issues(
        batch_products, batch.id, settings, all_recalled_ids
    )
    ineligible = [
        f"{product.product_code}: {', '.join(all_issues_by_id[product.id])}"
        for product in products
        if all_issues_by_id[product.id]
    ]
    if ineligible:
        fail(409, "PDF generation blocked. " + "; ".join(ineligible))

    labels = []
    for product in products:
        try:
            stored_image = read_media(product.qr_code.image_path, settings)
        except ValueError:
            fail(409, f"{product.product_code}: stored QR image path is invalid")
        if stored_image is None:
            fail(409, f"{product.product_code}: stored QR image is missing")
        labels.append((product.serial_number, stored_image.content, product.name))
    try:
        pdf_content = create_product_qr_print_pdf(
            labels, batch_label_format=True
        )
    except (OSError, ValueError) as error:
        detail = f"Batch QR PDF generation failed: {error}"
        logger.exception("Batch QR PDF generation failed for batch %s", batch.id)
        fail(500, detail)

    page_count = (len(products) + 11) // 12
    db.add(
        AuditLog(
            actor_user_id=actor.id,
            event_type="product.registration_batch_qr_pdf_generated",
            resource_type="registration_batch",
            resource_id=str(batch.id),
            event_metadata={
                "operation_status": "SUCCEEDED",
                "product_ids": [str(product.id) for product in products],
                "label_count": len(products),
                "page_count": page_count,
                "approval_statuses": [product.approval_status for product in products],
            },
            ip_address=request.client.host if request.client else None,
        )
    )
    db.commit()
    return Response(
        content=pdf_content,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'attachment; filename="hubiye-batch-qr-labels.pdf"',
            "Cache-Control": "private, no-store",
        },
    )
