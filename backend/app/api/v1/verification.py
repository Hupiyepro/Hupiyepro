from __future__ import annotations

from datetime import UTC, date, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.security import HTTPAuthorizationCredentials
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.v1.auth import (
    AppSettings,
    BearerCredentials,
    get_current_user,
)
from app.api.v1.customers import require_customer
from app.config import Settings
from app.database import get_db
from app.models import (
    Product,
    ProductBatch,
    ProductPrice,
    ProductQrCode,
    ProductRecall,
    ProductScan,
    ProductSerial,
    QualityInspection,
    SecurityAlert,
    User,
)
from app.price_service import current_prices_by_product, public_official_prices
from app.qr_codes import hash_verification_token
from app.schemas import (
    CustomerScanHistoryResponse,
    SerialVerificationResponse,
    VerificationBatch,
    VerificationProduct,
    VerificationResponse,
    VerifyProductRequest,
)

router = APIRouter(tags=["product verification"])
DbSession = Annotated[Session, Depends(get_db)]

STATUS_MESSAGES = {
    "VERIFIED": "Government records show this product is approved. A QR result alone cannot confirm the physical package is genuine or safe.",
    "NOT_APPROVED": "This product is not currently approved for public verification.",
    "EXPIRED": "The recorded batch expiry date has passed. Do not use this product.",
    "RECALLED": "Government records show this product has an active recall.",
    "SUSPENDED": "Government verification for this product is suspended.",
    "INVALID_QR": "This QR credential is not recognized or is not active.",
    "SUSPICIOUS_QR": "This QR credential has been revoked or is inactive. Contact the relevant authority for assistance.",
    "UNDER_INVESTIGATION": "This product or batch requires additional quality review. The available record is not a safety clearance.",
}


@router.get("/public/verify/serial/{serial_number}", response_model=SerialVerificationResponse)
def verify_product_by_serial(
    serial_number: str,
    db: DbSession,
) -> SerialVerificationResponse:
    """Look up an existing package serial without creating a scan history record."""
    serial = db.scalar(
        select(ProductSerial)
        .options(
            selectinload(ProductSerial.batch).selectinload(ProductBatch.product).selectinload(Product.manufacturer),
            selectinload(ProductSerial.batch).selectinload(ProductBatch.product).selectinload(Product.category),
            selectinload(ProductSerial.batch).selectinload(ProductBatch.product).selectinload(Product.importer),
        )
        .where(ProductSerial.serial_number == serial_number.strip())
    )
    now = datetime.now(UTC)
    if serial is None:
        product = db.scalar(
            select(Product)
            .options(
                selectinload(Product.manufacturer),
                selectinload(Product.category),
                selectinload(Product.importer),
                selectinload(Product.batches),
                selectinload(Product.qr_code),
            )
            .where(Product.serial_number == serial_number.strip())
        )
        if product is not None:
            batch = max(product.batches, key=lambda item: item.created_at, default=None)
            qr_code = product.qr_code
            has_active_recall = db.scalar(
                select(ProductRecall.id)
                .where(
                    ProductRecall.product_id == product.id,
                    ProductRecall.status == "ACTIVE",
                )
                .limit(1)
            ) is not None
            inspection_result = db.scalar(
                select(QualityInspection.result)
                .where(
                    QualityInspection.product_id == product.id,
                    (
                        QualityInspection.batch_id == batch.id
                        if batch is not None
                        else QualityInspection.batch_id.is_(None)
                    ),
                )
                .order_by(QualityInspection.inspected_at.desc())
                .limit(1)
            )
            result = _verify_status(
                product,
                batch,
                qr_active=bool(qr_code and qr_code.qr_active),
                qr_revoked=bool(qr_code and qr_code.qr_revoked_at is not None),
                has_active_recall=has_active_recall,
                inspection_result=inspection_result,
                today=now.date(),
            )
            prices = current_prices_by_product(db, [product.id], now).get(product.id, [])
            product_data = VerificationProduct(
                id=product.id,
                name=product.name,
                serial_number=product.serial_number,
                category=product.category.name,
                brand=product.brand,
                quality_information=product.quality_information,
                product_quality=product.product_quality,
                net_weight=product.net_weight,
                packaging_information=product.packaging_information,
                description=product.description,
                manufacturer=product.manufacturer.name,
                importer=product.importer.name if product.importer else None,
                country_of_origin=product.country_of_origin,
                image_url=(
                    f"/api/v1/public/products/{product.id}/image"
                    if product.image_path and result not in {"NOT_APPROVED", "SUSPENDED", "RECALLED"}
                    else None
                ),
                primary_image_url=(
                    product.primary_image_url
                    if result not in {"NOT_APPROVED", "SUSPENDED", "RECALLED"}
                    else None
                ),
                secondary_image_url=(
                    product.secondary_image_url
                    if result not in {"NOT_APPROVED", "SUSPENDED", "RECALLED"}
                    else None
                ),
                approval_status=product.approval_status,
                quality_status=batch.quality_status if batch else "UNKNOWN",
                official_mrp=next(
                    (price.official_mrp for price in prices if price.price_type == "MAXIMUM_RETAIL"),
                    None,
                ),
                currency=next(
                    (price.currency for price in prices if price.price_type == "MAXIMUM_RETAIL"),
                    None,
                ),
                official_prices=public_official_prices(prices),
            )
            return SerialVerificationResponse(
                result=result,
                message=STATUS_MESSAGES.get(result, "The serial-number record requires review."),
                verification_date=now,
                approval_status=product.approval_status,
                expiry_date=batch.expiry_date if batch else None,
                product=product_data,
                batch=(
                    VerificationBatch(
                        id=batch.id,
                        batch_code=batch.batch_code,
                        manufacture_date=batch.manufacture_date,
                        expiry_date=batch.expiry_date,
                        quality_status=batch.quality_status,
                        inspection_status=batch.inspection_status,
                        inspection_result=inspection_result,
                    )
                    if batch
                    else None
                ),
                serial_number=product.serial_number,
            )

    if serial is None or serial.batch is None or serial.batch.product is None:
        return SerialVerificationResponse(
            result="INVALID_SERIAL_NUMBER",
            message="No product record was found for this serial number.",
            verification_date=now,
            product=None,
            batch=None,
            serial_number=serial_number.strip() or None,
        )

    product = serial.batch.product
    has_active_recall = db.scalar(
        select(ProductRecall.id).where(ProductRecall.product_id == product.id, ProductRecall.status == "ACTIVE").limit(1)
    ) is not None
    inspection_result = db.scalar(
        select(QualityInspection.result)
        .where(QualityInspection.product_id == product.id, QualityInspection.batch_id == serial.batch.id)
        .order_by(QualityInspection.inspected_at.desc())
        .limit(1)
    )
    result = _verify_status(
        product,
        serial.batch,
        qr_active=serial.qr_active,
        qr_revoked=serial.qr_revoked_at is not None,
        has_active_recall=has_active_recall,
        inspection_result=inspection_result,
        today=now.date(),
    )
    prices = current_prices_by_product(db, [product.id], now).get(product.id, [])
    product_data = VerificationProduct(
        id=product.id,
        name=product.name,
        serial_number=product.serial_number,
        category=product.category.name,
        brand=product.brand,
        quality_information=product.quality_information,
        product_quality=product.product_quality,
        net_weight=product.net_weight,
        packaging_information=product.packaging_information,
        description=product.description,
        manufacturer=product.manufacturer.name,
        importer=product.importer.name if product.importer else None,
        country_of_origin=product.country_of_origin,
        image_url=(f"/api/v1/public/products/{product.id}/image" if product.image_path and result not in {"NOT_APPROVED", "SUSPENDED", "RECALLED"} else None),
        primary_image_url=(
            product.primary_image_url
            if result not in {"NOT_APPROVED", "SUSPENDED", "RECALLED"}
            else None
        ),
        secondary_image_url=(
            product.secondary_image_url
            if result not in {"NOT_APPROVED", "SUSPENDED", "RECALLED"}
            else None
        ),
        approval_status=product.approval_status,
        quality_status=serial.batch.quality_status,
        official_mrp=next((price.official_mrp for price in prices if price.price_type == "MAXIMUM_RETAIL"), None),
        currency=next((price.currency for price in prices if price.price_type == "MAXIMUM_RETAIL"), None),
        official_prices=public_official_prices(prices),
    )
    return SerialVerificationResponse(
        result=result,
        message=STATUS_MESSAGES.get(result, "The serial-number record requires review."),
        verification_date=now,
        approval_status=product.approval_status,
        expiry_date=serial.batch.expiry_date,
        product=product_data,
        batch=VerificationBatch(
            id=serial.batch.id,
            batch_code=serial.batch.batch_code,
            manufacture_date=serial.batch.manufacture_date,
            expiry_date=serial.batch.expiry_date,
            quality_status=serial.batch.quality_status,
            inspection_status=serial.batch.inspection_status,
            inspection_result=inspection_result,
        ),
        serial_number=serial.serial_number,
    )


def _response_from_scan(scan: ProductScan) -> VerificationResponse:
    if scan.verification_payload is None:
        raise HTTPException(status_code=409, detail="Stored verification result is unavailable")
    return VerificationResponse.model_validate(scan.verification_payload)


def _current_verification_result(db: Session, token_hash: str) -> str:
    row = db.execute(
        select(ProductSerial, ProductBatch, Product)
        .join(ProductBatch, ProductBatch.id == ProductSerial.batch_id)
        .join(Product, Product.id == ProductBatch.product_id)
        .where(ProductSerial.qr_token_hash == token_hash)
        .with_for_update(of=ProductSerial)
    ).first()
    serial, batch, product = row if row is not None else (None, None, None)
    product_qr = None
    if product is None:
        product_qr_row = db.execute(
            select(ProductQrCode, Product)
            .join(Product, Product.id == ProductQrCode.product_id)
            .where(ProductQrCode.token_hash == token_hash)
            .with_for_update(of=ProductQrCode)
        ).first()
        if product_qr_row is not None:
            product_qr, product = product_qr_row
    if product is None:
        return "INVALID_QR"

    has_active_recall = (
        db.scalar(
            select(ProductRecall.id)
            .where(
                ProductRecall.product_id == product.id,
                ProductRecall.status == "ACTIVE",
            )
            .limit(1)
        )
        is not None
    )
    inspection_filter = (
        QualityInspection.batch_id.is_(None)
        if batch is None
        else (QualityInspection.batch_id == batch.id)
        | QualityInspection.batch_id.is_(None)
    )
    inspection_result = db.scalar(
        select(QualityInspection.result)
        .where(
            QualityInspection.product_id == product.id,
            inspection_filter,
        )
        .order_by(QualityInspection.inspected_at.desc())
        .limit(1)
    )
    return _verify_status(
        product,
        batch,
        qr_active=serial.qr_active if serial is not None else product_qr.qr_active,
        qr_revoked=(
            serial.qr_revoked_at is not None
            if serial is not None
            else product_qr.qr_revoked_at is not None
        ),
        has_active_recall=has_active_recall,
        inspection_result=inspection_result,
        today=datetime.now(UTC).date(),
    )


def _replay_request(
    db: Session,
    request_id: UUID,
    token_hash: str,
) -> VerificationResponse | None:
    prior_request = db.scalar(
        select(ProductScan).where(ProductScan.idempotency_key == request_id)
    )
    if prior_request is None:
        return None
    if prior_request.token_hash != token_hash:
        raise HTTPException(status_code=409, detail="Request identifier was already used")
    if _current_verification_result(db, token_hash) != prior_request.result:
        raise HTTPException(
            status_code=409,
            detail="Verification status changed; submit a new verification request",
        )
    return _response_from_scan(prior_request)


def _optional_scanner(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None,
    db: Session,
    settings: Settings,
) -> User | None:
    if credentials is None:
        return None
    return get_current_user(request, credentials, db, settings)


def _build_verification_response(
    *,
    scan_id: UUID,
    result: str,
    scanned_at: datetime,
    approval_status: str | None,
    expiry_date: date | None,
    product: Product | None,
    batch: ProductBatch | None,
    inspection_result: str | None,
    serial: ProductSerial | None,
    official_prices: list[ProductPrice],
    repeated_scan: bool,
    repeated_scan_count: int,
) -> VerificationResponse:
    product_data = None
    if product is not None:
        product_data = VerificationProduct(
            id=product.id,
            name=product.name,
            serial_number=product.serial_number,
            category=product.category.name,
            brand=product.brand,
            quality_information=product.quality_information,
            product_quality=product.product_quality,
            net_weight=product.net_weight,
            packaging_information=product.packaging_information,
            description=product.description,
            manufacturer=product.manufacturer.name,
            importer=product.importer.name if product.importer else None,
            country_of_origin=product.country_of_origin,
            image_url=(
                f"/api/v1/public/products/{product.id}/image"
                if product.image_path and product.approval_status == "APPROVED" and product.is_active
                else None
            ),
            primary_image_url=(
                product.primary_image_url
                if product.approval_status == "APPROVED" and product.is_active
                else None
            ),
            secondary_image_url=(
                product.secondary_image_url
                if product.approval_status == "APPROVED" and product.is_active
                else None
            ),
            approval_status=product.approval_status,
            quality_status=(
                batch.quality_status
                if batch is not None
                else "PASSED" if inspection_result == "PASS" else "UNKNOWN"
            ),
            official_mrp=next(
                (
                    price.official_mrp
                    for price in official_prices
                    if price.price_type == "MAXIMUM_RETAIL"
                ),
                None,
            ),
            currency=next(
                (
                    price.currency
                    for price in official_prices
                    if price.price_type == "MAXIMUM_RETAIL"
                ),
                None,
            ),
            official_prices=public_official_prices(official_prices),
        )
    batch_data = (
        VerificationBatch(
            id=batch.id,
            batch_code=batch.batch_code,
            manufacture_date=batch.manufacture_date,
            expiry_date=batch.expiry_date,
            quality_status=batch.quality_status,
            inspection_status=batch.inspection_status,
            inspection_result=inspection_result,
        )
        if batch is not None
        else None
    )
    return VerificationResponse(
        scan_id=scan_id,
        result=result,
        message=STATUS_MESSAGES[result],
        verification_date=scanned_at,
        approval_status=approval_status,
        expiry_date=expiry_date,
        product=product_data,
        batch=batch_data,
        serial_number=(
            serial.serial_number
            if serial is not None
            else product.serial_number if product is not None else None
        ),
        repeated_scan=repeated_scan,
        repeated_scan_count=repeated_scan_count,
    )


def _verify_status(
    product: Product,
    batch: ProductBatch | None,
    *,
    qr_active: bool,
    qr_revoked: bool,
    has_active_recall: bool,
    inspection_result: str | None,
    today: date,
) -> str:
    if product.approval_status == "RECALLED" or has_active_recall:
        return "RECALLED"
    if product.approval_status == "SUSPENDED":
        return "SUSPENDED"
    if product.approval_status != "APPROVED":
        return "NOT_APPROVED"
    if not product.is_active:
        return "SUSPENDED"
    if qr_revoked or not qr_active:
        return "SUSPICIOUS_QR"
    if batch is not None and batch.expiry_date is not None and batch.expiry_date < today:
        return "EXPIRED"
    if inspection_result in {"FAIL", "PENDING"}:
        return "UNDER_INVESTIGATION"
    if batch is None:
        if inspection_result != "PASS":
            return "UNDER_INVESTIGATION"
    elif batch.quality_status != "PASSED" or batch.inspection_status != "PASSED":
        return "UNDER_INVESTIGATION"
    return "VERIFIED"


@router.post("/public/verify", response_model=VerificationResponse)
def verify_product(
    payload: VerifyProductRequest,
    request: Request,
    db: DbSession,
    settings: AppSettings,
    credentials: BearerCredentials,
) -> VerificationResponse:
    token_hash = hash_verification_token(payload.token)
    replay = _replay_request(db, payload.request_id, token_hash)
    if replay is not None:
        return replay

    scanner = _optional_scanner(request, credentials, db, settings)
    row = db.execute(
        select(ProductSerial, ProductBatch, Product)
        .join(ProductBatch, ProductBatch.id == ProductSerial.batch_id)
        .join(Product, Product.id == ProductBatch.product_id)
        .options(
            selectinload(Product.manufacturer),
            selectinload(Product.category),
            selectinload(Product.importer),
        )
        .where(ProductSerial.qr_token_hash == token_hash)
        .with_for_update(of=ProductSerial)
    ).first()
    serial, batch, product = row if row is not None else (None, None, None)
    product_qr = None
    if product is None:
        product_qr_row = db.execute(
            select(ProductQrCode, Product)
            .join(Product, Product.id == ProductQrCode.product_id)
            .options(
                selectinload(Product.manufacturer),
                selectinload(Product.category),
                selectinload(Product.importer),
            )
            .where(ProductQrCode.token_hash == token_hash)
            .with_for_update(of=ProductQrCode)
        ).first()
        if product_qr_row is not None:
            product_qr, product = product_qr_row
    now = datetime.now(UTC)

    repeated_scan_count = 0
    inspection_result = None
    if serial is None and product_qr is None:
        result = "INVALID_QR"
        official_prices = []
    else:
        if serial is not None:
            repeated_scan_count = db.scalar(
                select(func.count())
                .select_from(ProductScan)
                .where(ProductScan.product_serial_id == serial.id)
            )
        else:
            repeated_scan_count = db.scalar(
                select(func.count())
                .select_from(ProductScan)
                .where(
                    ProductScan.token_hash == token_hash,
                    ProductScan.scan_type.in_(("CUSTOMER_QR_SCAN", "ADMIN_VERIFICATION")),
                )
            )
        repeated_scan_count = repeated_scan_count or 0
        has_active_recall = (
            db.scalar(
                select(ProductRecall.id)
                .where(
                    ProductRecall.product_id == product.id,
                    ProductRecall.status == "ACTIVE",
                )
                .limit(1)
            )
            is not None
        )
        inspection_filter = (
            QualityInspection.batch_id.is_(None)
            if batch is None
            else (QualityInspection.batch_id == batch.id)
            | QualityInspection.batch_id.is_(None)
        )
        inspection_result = db.scalar(
            select(QualityInspection.result)
            .where(
                QualityInspection.product_id == product.id,
                inspection_filter,
            )
            .order_by(QualityInspection.inspected_at.desc())
            .limit(1)
        )
        result = _verify_status(
            product,
            batch,
            qr_active=(
                serial.qr_active if serial is not None else product_qr.qr_active
            ),
            qr_revoked=(
                serial.qr_revoked_at is not None
                if serial is not None
                else product_qr.qr_revoked_at is not None
            ),
            has_active_recall=has_active_recall,
            inspection_result=inspection_result,
            today=now.date(),
        )
        official_prices = current_prices_by_product(db, [product.id], now).get(product.id, [])

    scan = ProductScan(
        product_serial_id=serial.id if serial else None,
        product_id=product.id if product else None,
        batch_id=batch.id if batch else None,
        scanned_by_user_id=scanner.id if scanner else None,
        result=result,
        scan_type=(
            "ADMIN_VERIFICATION"
            if scanner
            and any(
                role.is_active and role.scope == "GOVERNMENT"
                for role in scanner.roles
            )
            else "CUSTOMER_QR_SCAN"
        ),
        token_hash=token_hash,
        idempotency_key=payload.request_id,
        scanned_at=now,
    )
    db.add(scan)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        replay = _replay_request(db, payload.request_id, token_hash)
        if replay is not None:
            return replay
        raise
    repeated_scan = repeated_scan_count > 0
    if repeated_scan and product is not None:
        scan_serial = serial.serial_number if serial is not None else product.serial_number
        alert_description = (
            f"Repeated scans observed for serial {scan_serial}. "
            "This is a review signal only; it does not prove counterfeit status."
        )
        existing_alert = db.scalar(
            select(SecurityAlert.id).where(
                SecurityAlert.alert_type == "REPEATED_QR_SCANS",
                SecurityAlert.status == "OPEN",
                SecurityAlert.product_id == product.id,
                SecurityAlert.batch_id == (batch.id if batch else None),
                SecurityAlert.description == alert_description,
            )
        )
        if existing_alert is None:
            db.add(
                SecurityAlert(
                    product_id=product.id,
                    batch_id=batch.id if batch else None,
                    alert_type="REPEATED_QR_SCANS",
                    severity="MEDIUM",
                    description=alert_description,
                )
            )
    response = _build_verification_response(
        scan_id=scan.id,
        result=result,
        scanned_at=now,
        approval_status=product.approval_status if product is not None else None,
        expiry_date=batch.expiry_date if batch is not None else None,
        product=None if result == "NOT_APPROVED" else product,
        batch=None if result == "NOT_APPROVED" else batch,
        inspection_result=None if result == "NOT_APPROVED" else inspection_result,
        serial=None if result == "NOT_APPROVED" else serial,
        official_prices=[] if result == "NOT_APPROVED" else official_prices,
        repeated_scan=repeated_scan,
        repeated_scan_count=repeated_scan_count + 1 if serial or product_qr else 0,
    )
    scan.verification_payload = response.model_dump(mode="json")
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        replay = _replay_request(db, payload.request_id, token_hash)
        if replay is not None:
            return replay
        raise
    return response


@router.get("/customer/scans", response_model=CustomerScanHistoryResponse)
def customer_scan_history(
    db: DbSession,
    user: Annotated[User, Depends(require_customer)],
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
) -> CustomerScanHistoryResponse:
    filters = (ProductScan.scanned_by_user_id == user.id,)
    total = db.scalar(
        select(func.count()).select_from(ProductScan).where(*filters)
    ) or 0
    scans = db.scalars(
        select(ProductScan)
        .where(*filters)
        .order_by(ProductScan.scanned_at.desc(), ProductScan.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return CustomerScanHistoryResponse(
        items=[_response_from_scan(scan) for scan in scans],
        page=page,
        page_size=page_size,
        total=total,
    )
