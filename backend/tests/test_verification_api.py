from datetime import UTC, date, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, select

from app.models import (
    AuthSession,
    City,
    CustomerProfile,
    Importer,
    Manufacturer,
    Product,
    ProductBatch,
    ProductCategory,
    ProductQrCode,
    ProductRecall,
    ProductScan,
    ProductSerial,
    QualityInspection,
    Region,
    Role,
    SecurityAlert,
    User,
)
from app.qr_codes import create_verification_token, hash_verification_token
from app.security import create_access_token, hash_password


def create_package(
    db_session,
    *,
    approval_status: str = "APPROVED",
    expiry_date: date | None = None,
    quality_status: str = "PASSED",
    inspection_status: str = "PASSED",
    revoked: bool = False,
) -> tuple[Product, ProductBatch, ProductSerial, str]:
    admin_role = db_session.scalar(
        select(Role).where(Role.name == "ADMIN_GOVERNMENT")
    )
    if admin_role is None:
        admin_role = Role(name="ADMIN_GOVERNMENT", is_super_admin=True)
        db_session.add(admin_role)
        db_session.flush()
    admin = User(
        username=f"verification-admin-{uuid4().hex[:8]}",
        password_hash=hash_password("Strong-government-password-41"),
        roles=[admin_role],
    )
    category = ProductCategory(name=f"Category {uuid4().hex[:8]}")
    manufacturer = Manufacturer(name=f"Manufacturer {uuid4().hex[:8]}")
    db_session.add_all([admin, category, manufacturer])
    db_session.flush()
    product = Product(
        product_code=f"VERIFY-{uuid4().hex[:10]}",
        serial_number=f"HP-{uuid4().hex[:10]}",
        name="Verification test product",
        brand="Test brand",
        category_id=category.id,
        manufacturer_id=manufacturer.id,
        country_of_origin="Somalia",
        created_by_user_id=admin.id,
        approval_status=approval_status,
    )
    batch = ProductBatch(
        product=product,
        batch_code=f"BATCH-{uuid4().hex[:8]}",
        expiry_date=expiry_date,
        quantity=1,
        quality_status=quality_status,
        inspection_status=inspection_status,
    )
    token = create_verification_token()
    serial = ProductSerial(
        batch=batch,
        serial_number=f"SERIAL-{uuid4().hex[:10]}",
        qr_token_hash=hash_verification_token(token),
        qr_active=approval_status == "APPROVED" and not revoked,
        qr_revoked_at=datetime.now(UTC) if revoked else None,
        qr_revocation_reason="Test revocation" if revoked else None,
    )
    db_session.add_all([product, batch, serial])
    db_session.commit()
    return product, batch, serial, token


def verify(client, token: str, *, request_id=None, headers=None):
    return client.post(
        "/api/v1/public/verify",
        headers=headers,
        json={
            "token": token,
            "request_id": str(request_id or uuid4()),
        },
    )


def create_access_headers(db_session, user: User, test_settings) -> dict[str, str]:
    auth_session = AuthSession(
        user_id=user.id,
        expires_at=datetime.now(UTC) + timedelta(days=1),
    )
    db_session.add(auth_session)
    db_session.commit()
    token, _ = create_access_token(user.id, auth_session.id, test_settings)
    return {"Authorization": f"Bearer {token}"}


def test_verification_checks_approval_expiry_quality_recall_and_revocation(
    client, db_session
) -> None:
    cases = [
        ("DRAFT", None, "PASSED", "PASSED", False, "NOT_APPROVED"),
        ("REJECTED", date.today() + timedelta(days=10), "PASSED", "PASSED", False, "NOT_APPROVED"),
        ("APPROVED", date.today() - timedelta(days=1), "PASSED", "PASSED", False, "EXPIRED"),
        ("APPROVED", None, "PENDING", "PASSED", False, "UNDER_INVESTIGATION"),
        ("SUSPENDED", None, "PASSED", "PASSED", False, "SUSPENDED"),
        ("RECALLED", None, "PASSED", "PASSED", False, "RECALLED"),
        ("APPROVED", None, "PASSED", "PASSED", True, "SUSPICIOUS_QR"),
        ("APPROVED", None, "PASSED", "PASSED", False, "VERIFIED"),
    ]

    for product_status, expiry, quality, inspection, revoked, expected in cases:
        _, _, _, token = create_package(
            db_session,
            approval_status=product_status,
            expiry_date=expiry,
            quality_status=quality,
            inspection_status=inspection,
            revoked=revoked,
        )
        response = verify(client, token)
        assert response.status_code == 200
        assert response.json()["result"] == expected
        assert response.json()["approval_status"] == product_status
        assert response.json()["expiry_date"] == (expiry.isoformat() if expiry else None)
        if expected == "NOT_APPROVED":
            assert response.json()["product"] is None
            assert response.json()["batch"] is None

    invalid = verify(client, "unknown-token")
    assert invalid.status_code == 200
    assert invalid.json()["result"] == "INVALID_QR"
    assert invalid.json()["product"] is None


def test_verification_returns_product_and_batch_details_without_fabricated_values(
    client, db_session
) -> None:
    product, batch, _, token = create_package(db_session)
    importer = Importer(name=f"Importer {uuid4().hex[:8]}")
    db_session.add(importer)
    product.description = "Keep refrigerated."
    product.quality_information = "Premium grade"
    product.product_quality = "premium"
    product.net_weight = "250 g"
    product.packaging_information = "Sealed pouch"
    product.importer = importer
    batch.manufacture_date = date(2025, 3, 14)
    batch.expiry_date = date(2027, 3, 14)
    db_session.commit()

    response = verify(client, token)

    assert response.status_code == 200
    assert response.json()["product"] == {
        "id": str(product.id),
        "name": product.name,
        "serial_number": product.serial_number,
        "category": product.category.name,
        "brand": product.brand,
        "quality_information": "Premium grade",
        "product_quality": "premium",
        "net_weight": "250 g",
        "packaging_information": "Sealed pouch",
        "description": "Keep refrigerated.",
        "manufacturer": product.manufacturer.name,
        "importer": importer.name,
        "country_of_origin": product.country_of_origin,
        "image_url": None,
        "primary_image_url": None,
        "secondary_image_url": None,
        "approval_status": "APPROVED",
        "quality_status": "PASSED",
        "official_mrp": None,
        "currency": None,
        "official_prices": [],
    }
    assert response.json()["batch"]["batch_code"] == batch.batch_code
    assert response.json()["batch"]["manufacture_date"] == "2025-03-14"
    assert response.json()["batch"]["expiry_date"] == "2027-03-14"

    serial_response = client.get(
        f"/api/v1/public/verify/serial/{product.serial_number}"
    )
    assert serial_response.status_code == 200
    assert serial_response.json()["product"]["quality_information"] == "Premium grade"
    assert serial_response.json()["product"]["product_quality"] == "premium"
    assert serial_response.json()["product"]["net_weight"] == "250 g"
    assert serial_response.json()["product"]["packaging_information"] == "Sealed pouch"
    assert serial_response.json()["product"]["description"] == "Keep refrigerated."
    assert serial_response.json()["product"]["importer"] == importer.name
    assert serial_response.json()["batch"]["manufacture_date"] == "2025-03-14"
    assert serial_response.json()["expiry_date"] == "2027-03-14"

    product.brand = None
    product.quality_information = None
    product.product_quality = None
    product.net_weight = None
    product.packaging_information = None
    product.description = None
    product.importer = None
    product.country_of_origin = None
    batch.manufacture_date = None
    batch.expiry_date = None
    db_session.commit()
    missing_info = verify(client, token)

    assert missing_info.status_code == 200
    assert missing_info.json()["product"]["brand"] is None
    assert missing_info.json()["product"]["quality_information"] is None
    assert missing_info.json()["product"]["product_quality"] is None
    assert missing_info.json()["product"]["net_weight"] is None
    assert missing_info.json()["product"]["packaging_information"] is None
    assert missing_info.json()["product"]["description"] is None
    assert missing_info.json()["product"]["importer"] is None
    assert missing_info.json()["product"]["country_of_origin"] is None
    assert missing_info.json()["batch"]["manufacture_date"] is None
    assert missing_info.json()["batch"]["expiry_date"] is None


def test_product_level_qr_requires_approval_and_a_passing_quality_inspection(
    client, db_session
) -> None:
    admin_role = Role(name="ADMIN_GOVERNMENT", is_super_admin=True)
    admin = User(
        username=f"product-qr-admin-{uuid4().hex[:8]}",
        password_hash=hash_password("Strong-government-password-41"),
        roles=[admin_role],
    )
    category = ProductCategory(name=f"Product QR category {uuid4().hex[:8]}")
    manufacturer = Manufacturer(name=f"Product QR manufacturer {uuid4().hex[:8]}")
    db_session.add_all([admin, category, manufacturer])
    db_session.flush()
    product = Product(
        product_code=f"HP-PRD-{uuid4().hex[:6]}",
        serial_number=f"HP-{uuid4().hex[:8]}",
        name="Product-level QR test",
        category_id=category.id,
        manufacturer_id=manufacturer.id,
        created_by_user_id=admin.id,
        approval_status="DRAFT",
    )
    token = create_verification_token()
    qr_code = ProductQrCode(
        product=product,
        token_hash=hash_verification_token(token),
        image_path="qr/test-product.png",
    )
    db_session.add_all([product, qr_code])
    db_session.commit()

    pending = verify(client, token)
    assert pending.status_code == 200
    assert pending.json()["result"] == "NOT_APPROVED"
    assert pending.json()["product"] is None

    product.approval_status = "APPROVED"
    qr_code.qr_active = True
    db_session.add(QualityInspection(product_id=product.id, result="PENDING"))
    db_session.commit()
    awaiting_inspection = verify(client, token)
    assert awaiting_inspection.status_code == 200
    assert awaiting_inspection.json()["result"] == "UNDER_INVESTIGATION"

    db_session.add(QualityInspection(product_id=product.id, result="PASS"))
    db_session.commit()
    verified = verify(client, token)
    assert verified.status_code == 200
    assert verified.json()["result"] == "VERIFIED"
    assert verified.json()["serial_number"] == product.serial_number
    assert verified.json()["batch"] is None
    assert verified.json()["product"]["category"] == category.name

    request_id = uuid4()
    first_replayable = verify(client, token, request_id=request_id)
    assert first_replayable.status_code == 200
    assert first_replayable.json()["result"] == "VERIFIED"

    qr_code.qr_active = False
    qr_code.qr_revoked_at = datetime.now(UTC)
    qr_code.qr_revocation_reason = "Security test"
    db_session.commit()

    stale_replay = verify(client, token, request_id=request_id)
    assert stale_replay.status_code == 409
    assert "status changed" in stale_replay.json()["detail"]

    current_status = verify(client, token)
    assert current_status.status_code == 200
    assert current_status.json()["result"] == "SUSPICIOUS_QR"


def test_verification_records_linked_scan_hash_and_idempotent_repeats(
    client, db_session, test_settings
) -> None:
    product, batch, serial, token = create_package(db_session)
    request_id = uuid4()

    first = verify(client, token, request_id=request_id)
    replay = verify(client, token, request_id=request_id)
    repeated = verify(client, token)

    assert first.status_code == replay.status_code == repeated.status_code == 200
    assert first.json()["scan_id"] == replay.json()["scan_id"]
    assert first.json()["repeated_scan"] is False
    assert repeated.json()["result"] == "VERIFIED"
    assert repeated.json()["repeated_scan"] is True
    assert repeated.json()["repeated_scan_count"] == 2
    assert db_session.scalar(select(func.count()).select_from(ProductScan)) == 2
    scan = db_session.scalar(
        select(ProductScan).where(ProductScan.id == UUID(first.json()["scan_id"]))
    )
    assert scan is not None
    assert scan.product_id == product.id
    assert scan.batch_id == batch.id
    assert scan.product_serial_id == serial.id
    assert scan.token_hash == hash_verification_token(token)
    assert token not in str(scan.verification_payload)
    alert = db_session.scalar(
        select(SecurityAlert).where(SecurityAlert.alert_type == "REPEATED_QR_SCANS")
    )
    assert alert is not None
    assert "does not prove counterfeit status" in alert.description
    admin = db_session.get(User, product.created_by_user_id)
    review_headers = create_access_headers(db_session, admin, test_settings)
    review = client.get("/api/v1/admin/scans", headers=review_headers)
    assert review.status_code == 200
    assert {item["repeat_count"] for item in review.json()["items"]} == {2}

    token_mismatch = verify(client, "different-token", request_id=request_id)
    assert token_mismatch.status_code == 409


def test_active_recall_record_overrides_approved_product(client, db_session) -> None:
    product, _, _, token = create_package(db_session)
    db_session.add(
        ProductRecall(
            product_id=product.id,
            reason="Recall test",
            announced_by_user_id=product.created_by_user_id,
        )
    )
    db_session.commit()

    response = verify(client, token)

    assert response.status_code == 200
    assert response.json()["result"] == "RECALLED"


def test_failed_quality_inspection_overrides_passing_batch(client, db_session) -> None:
    product, batch, _, token = create_package(db_session)
    db_session.add(
        QualityInspection(
            product_id=product.id,
            batch_id=batch.id,
            result="FAIL",
            notes="Test inspection",
        )
    )
    db_session.commit()

    response = verify(client, token)

    assert response.status_code == 200
    assert response.json()["result"] == "UNDER_INVESTIGATION"
    assert response.json()["batch"]["inspection_result"] == "FAIL"


def test_customer_history_and_government_scan_review_authorization(
    client, db_session, test_settings
) -> None:
    _, _, _, token = create_package(db_session)
    customer_role = Role(name="CUSTOMER", scope="CUSTOMER")
    admin_role = db_session.scalar(
        select(Role).where(Role.name == "ADMIN_GOVERNMENT")
    )
    if admin_role is None:
        admin_role = Role(name="ADMIN_GOVERNMENT", is_super_admin=True)
    admin_role.name = "Renamed Government Role"
    customer = User(
        username=f"scan-customer-{uuid4().hex[:8]}",
        password_hash=hash_password("Strong-customer-password-41"),
        roles=[customer_role],
        customer_profile=CustomerProfile(
            phone_number=f"+25261{uuid4().int % 10**7:07d}",
            phone_verified_at=datetime.now(UTC),
        ),
    )
    admin = User(
        username=f"scan-admin-{uuid4().hex[:8]}",
        password_hash=hash_password("Strong-government-password-41"),
        roles=[admin_role],
    )
    db_session.add_all([customer, admin])
    db_session.commit()
    customer_headers = create_access_headers(db_session, customer, test_settings)
    admin_headers = create_access_headers(db_session, admin, test_settings)

    recorded = verify(client, token, headers=customer_headers)
    history = client.get("/api/v1/customer/scans", headers=customer_headers)
    anonymous_history = client.get("/api/v1/customer/scans")
    customer_review = client.get("/api/v1/admin/scans", headers=customer_headers)
    admin_review = client.get("/api/v1/admin/scans", headers=admin_headers)
    anonymous_review = client.get("/api/v1/admin/scans")

    assert recorded.status_code == history.status_code == 200
    assert history.json()["total"] == 1
    assert history.json()["items"][0]["scan_id"] == recorded.json()["scan_id"]
    assert anonymous_history.status_code == 401
    assert customer_review.status_code == 403
    assert admin_review.status_code == 200
    assert admin_review.json()["total"] == 1
    assert anonymous_review.status_code == 401


def test_customer_dashboard_resolves_product_level_scan(client, db_session, test_settings) -> None:
    product, _, _, _ = create_package(db_session)
    region = Region(name=f"Dashboard region {uuid4().hex[:8]}")
    city = City(region=region, name=f"Dashboard city {uuid4().hex[:8]}")
    db_session.add(city)
    db_session.flush()
    customer_role = Role(name="CUSTOMER", scope="CUSTOMER")
    customer = User(
        username=f"dashboard-customer-{uuid4().hex[:8]}",
        password_hash=hash_password("Strong-customer-password-41"),
        roles=[customer_role],
        customer_profile=CustomerProfile(
            display_name="Dashboard Customer",
            phone_number=f"+25261{uuid4().int % 10**7:07d}",
            city_id=city.id,
            phone_verified_at=datetime.now(UTC),
        ),
    )
    token = create_verification_token()
    db_session.add_all(
        [
            customer,
            ProductQrCode(
                product_id=product.id,
                token_hash=hash_verification_token(token),
                image_path="qr/dashboard-product.png",
                qr_active=True,
            ),
            QualityInspection(product_id=product.id, result="PASS"),
        ]
    )
    db_session.commit()
    customer_headers = create_access_headers(db_session, customer, test_settings)

    verification = verify(client, token, headers=customer_headers)
    dashboard = client.get("/api/v1/customer/dashboard", headers=customer_headers)

    assert verification.status_code == 200
    assert verification.json()["result"] == "VERIFIED"
    assert dashboard.status_code == 200, dashboard.text
    assert dashboard.json()["recent_scans"][0]["product"] == product.name


def test_government_can_revoke_qr_and_approval_does_not_reactivate_it(
    client, db_session, test_settings
) -> None:
    product, _, serial, token = create_package(db_session)
    admin_role = db_session.scalar(
        select(Role).where(Role.name == "ADMIN_GOVERNMENT")
    )
    admin = User(
        username=f"revoke-admin-{uuid4().hex[:8]}",
        password_hash=hash_password("Strong-government-password-41"),
        roles=[admin_role],
    )
    db_session.add(admin)
    db_session.commit()
    headers = create_access_headers(db_session, admin, test_settings)

    unauthorized = client.post(
        f"/api/v1/admin/serials/{serial.id}/revoke",
        json={"reason": "Government investigation"},
    )
    revoked = client.post(
        f"/api/v1/admin/serials/{serial.id}/revoke",
        headers=headers,
        json={"reason": "Government investigation"},
    )
    republish = client.post(
        f"/api/v1/admin/products/{product.id}/approval",
        headers=headers,
        json={"action": "PUBLISH"},
    )
    verification = verify(client, token)

    assert unauthorized.status_code == 401
    assert revoked.status_code == 200
    assert revoked.json()["qr_active"] is False
    assert revoked.json()["qr_revoked_at"]
    assert republish.status_code == 200
    assert republish.json()["batches"][0]["serials"][0]["qr_active"] is False
    assert verification.status_code == 200
    assert verification.json()["result"] == "SUSPICIOUS_QR"
