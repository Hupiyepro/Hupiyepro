import re
from datetime import UTC, date, datetime, timedelta
from io import BytesIO
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from PIL import Image
from sqlalchemy import select

from app.api.v1.products import next_product_sequence_value
from app.models import (
    AuthSession,
    Importer,
    Manufacturer,
    Product,
    ProductBatch,
    ProductCategory,
    ProductPrice,
    ProductQrCode,
    ProductScan,
    ProductSerial,
    QualityInspection,
    Role,
    User,
)
from app.qr_codes import hash_verification_token, save_qr_image
from app.security import create_access_token, hash_password

ADMIN_PASSWORD = "Strong-government-password-41"


@pytest.fixture
def product_sequence_values(monkeypatch):
    values = {"product_code_seq": 0, "product_serial_seq": 0}

    def next_test_value(_db_session, sequence_name: str) -> int:
        values[sequence_name] += 1
        return values[sequence_name]

    monkeypatch.setattr(
        "app.api.v1.products.next_product_sequence_value",
        next_test_value,
    )


def create_admin(client, db_session) -> dict[str, str]:
    role = db_session.scalar(select(Role).where(Role.name == "ADMIN_GOVERNMENT"))
    if role is None:
        role = Role(name="ADMIN_GOVERNMENT", is_super_admin=True)
        db_session.add(role)
    username = f"stage2-admin-{uuid4().hex[:12]}"
    db_session.add(
        User(username=username, password_hash=hash_password(ADMIN_PASSWORD), roles=[role])
    )
    db_session.commit()
    response = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": ADMIN_PASSWORD},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_product(
    client,
    headers,
    quality_information: str | None = None,
    *,
    product_quality: str | None = None,
    net_weight: str | None = None,
    packaging_information: str | None = None,
) -> dict:
    category = client.post(
        "/api/v1/admin/products/categories",
        headers=headers,
        json={"name": f"Category {uuid4().hex[:8]}"},
    )
    manufacturer = client.post(
        "/api/v1/admin/products/manufacturers",
        headers=headers,
        json={"name": f"Manufacturer {uuid4().hex[:8]}", "country": "Test country"},
    )
    assert category.status_code == 201
    assert manufacturer.status_code == 201
    image = BytesIO()
    Image.new("RGB", (4, 4), color="white").save(image, format="PNG")
    data = {
        "name": "Test product",
        "brand": "Test brand",
        "category_id": category.json()["id"],
        "manufacturer_id": manufacturer.json()["id"],
        "country_of_origin": "Test country",
        "description": "Registered by an API test",
    }
    if quality_information is not None:
        data["quality_information"] = quality_information
    if product_quality is not None:
        data["product_quality"] = product_quality
    if net_weight is not None:
        data["net_weight"] = net_weight
    if packaging_information is not None:
        data["packaging_information"] = packaging_information
    response = client.post(
        "/api/v1/admin/products",
        headers=headers,
        data=data,
        files={"file": ("product.png", image.getvalue(), "image/png")},
    )
    assert response.status_code == 201, response.text
    return response.json()


def test_product_routes_require_government_admin_and_generate_unique_identifiers(
    client, db_session, test_settings, product_sequence_values
) -> None:
    assert client.get("/api/v1/admin/products").status_code == 401
    assert client.get("/api/v1/admin/scans").status_code == 401

    customer_role = Role(name="CUSTOMER", scope="CUSTOMER")
    customer = User(
        username="stage2-customer",
        password_hash=hash_password(ADMIN_PASSWORD),
        roles=[customer_role],
    )
    db_session.add(customer)
    db_session.flush()
    customer_session = AuthSession(
        user_id=customer.id,
        expires_at=datetime.now(UTC) + timedelta(days=1),
    )
    db_session.add(customer_session)
    db_session.commit()
    customer_token, _ = create_access_token(customer.id, customer_session.id, test_settings)
    forbidden = client.get(
        "/api/v1/admin/products",
        headers={"Authorization": f"Bearer {customer_token}"},
    )
    forbidden_scans = client.get(
        "/api/v1/admin/scans",
        headers={"Authorization": f"Bearer {customer_token}"},
    )
    assert forbidden.status_code == 403


    headers = create_admin(client, db_session)
    product = create_product(client, headers)
    unauthorized_approval = client.post(
        f"/api/v1/admin/products/{product['id']}/approval",
        headers={"Authorization": f"Bearer {customer_token}"},
        json={"action": "APPROVE"},
    )
    updated = client.patch(
        f"/api/v1/admin/products/{product['id']}",
        headers=headers,
        json={"name": "Updated test product"},
    )
    duplicate_code_update = client.patch(
        f"/api/v1/admin/products/{product['id']}",
        headers=headers,
        json={"product_code": "MANUAL-CODE"},
    )
    second_product = create_product(client, headers)
    missing_image = client.post(
        "/api/v1/admin/products",
        headers=headers,
        data={
            "name": "No image product",
            "brand": "Test brand",
            "category_id": product["category"]["id"],
            "manufacturer_id": product["manufacturer"]["id"],
            "country_of_origin": "Test country",
        },
    )
    filtered = client.get(
        f"/api/v1/admin/products?search={product['product_code']}",
        headers=headers,
    )
    all_products = client.get("/api/v1/admin/products?page_size=20", headers=headers)
    submitted = client.post(
        f"/api/v1/admin/products/{second_product['id']}/approval",
        headers=headers,
        json={"action": "SUBMIT"},
    )
    pending_products = client.get(
        "/api/v1/admin/products?status=PENDING_REVIEW",
        headers=headers,
    )
    brand_filtered = client.get(
        "/api/v1/admin/products?brand=Test%20brand",
        headers=headers,
    )
    archived = client.post(
        f"/api/v1/admin/products/{product['id']}/archive",
        headers=headers,
    )
    archived_product = client.get(f"/api/v1/admin/products/{product['id']}", headers=headers)

    assert unauthorized_approval.status_code == 403
    assert forbidden_scans.status_code == 403
    assert updated.status_code == 200
    assert updated.json()["name"] == "Updated test product"
    assert duplicate_code_update.status_code == 422
    assert missing_image.status_code == 422
    assert product["product_code"].startswith("HP-PRD-")
    assert product["serial_number"].startswith("HP-")
    assert second_product["product_code"] != product["product_code"]
    assert second_product["serial_number"] != product["serial_number"]
    assert product["has_image"] is True
    assert product["qr_generated"] is True
    assert product["qr_active"] is False
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["id"] == product["id"]
    assert all_products.status_code == 200
    assert all(item["approval_status"] == "DRAFT" for item in all_products.json()["items"])
    assert all(item["image_url"] for item in all_products.json()["items"])
    assert all(item["qr_generated"] is True for item in all_products.json()["items"])
    assert submitted.status_code == 200
    assert pending_products.status_code == 200
    assert [item["id"] for item in pending_products.json()["items"]] == [second_product["id"]]
    assert brand_filtered.status_code == 200
    assert brand_filtered.json()["total"] == 2
    product_qr = db_session.scalar(
        select(ProductQrCode).where(ProductQrCode.product_id == UUID(product["id"]))
    )
    registration_record = db_session.scalar(
        select(ProductScan).where(
            ProductScan.product_id == UUID(product["id"]),
            ProductScan.scan_type == "SYSTEM_REGISTRATION",
        )
    )
    assert product_qr is not None
    assert len(product_qr.token_hash) == 64
    assert product_qr.qr_active is False
    assert registration_record is not None
    assert registration_record.result == "NOT_APPROVED"
    scan_list = client.get(
        "/api/v1/admin/scans",
        headers=headers,
        params={"scan_type": "SYSTEM_REGISTRATION", "search": product["product_code"]},
    )
    assert scan_list.status_code == 200
    assert scan_list.json()["total"] == 1
    registration_item = scan_list.json()["items"][0]
    assert registration_item["product_name"] == "Updated test product"
    assert registration_item["product_code"] == product["product_code"]
    assert registration_item["serial_number"] == product["serial_number"]
    assert registration_item["qr_status"] == "INACTIVE"
    assert registration_item["approval_status"] == "DRAFT"
    assert registration_item["product_image_url"] == (
        f"/api/v1/admin/products/{product['id']}/image"
    )
    dashboard = client.get("/api/v1/admin/dashboard", headers=headers)
    assert dashboard.status_code == 200
    assert dashboard.json()["stats"]["scans_last_7_days"] == 0
    assert dashboard.json()["recent_scans"] == []
    assert client.get(
        f"/api/v1/admin/products/{product['id']}/qr.png",
        headers=headers,
    ).status_code == 404
    assert archived.status_code == 204
    assert archived_product.status_code == 200
    assert archived_product.json()["is_active"] is False
    inactive_submit = client.post(
        f"/api/v1/admin/products/{product['id']}/approval",
        headers=headers,
        json={"action": "SUBMIT"},
    )
    assert inactive_submit.status_code == 409


def test_product_can_be_created_and_updated_with_external_image_urls(
    client, db_session, product_sequence_values
) -> None:
    headers = create_admin(client, db_session)
    category = client.post(
        "/api/v1/admin/products/categories",
        headers=headers,
        json={"name": f"External image category {uuid4().hex[:8]}"},
    )
    manufacturer = client.post(
        "/api/v1/admin/products/manufacturers",
        headers=headers,
        json={"name": f"External image manufacturer {uuid4().hex[:8]}"},
    )
    primary_url = (
        "https://user86394.na.imgto.link/public/20261227/"
        "c92eaac611dd7bbf738e1dd4-bariis-sample.avif"
    )
    secondary_url = "https://images.example.test/product-detail.webp"
    response = client.post(
        "/api/v1/admin/products",
        headers=headers,
        data={
            "name": "External image product",
            "brand": "Test brand",
            "category_id": category.json()["id"],
            "manufacturer_id": manufacturer.json()["id"],
            "country_of_origin": "Test country",
            "primary_image_url": primary_url,
            "secondary_image_url": secondary_url,
        },
    )

    assert response.status_code == 201, response.text
    assert response.json()["has_image"] is True
    assert response.json()["image_url"] is None
    assert response.json()["primary_image_url"] == primary_url
    assert response.json()["secondary_image_url"] == secondary_url

    updated_url = "https://images.example.test/replacement.png"
    updated = client.patch(
        f"/api/v1/admin/products/{response.json()['id']}",
        headers=headers,
        json={"primary_image_url": updated_url},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["primary_image_url"] == updated_url
    assert updated.json()["secondary_image_url"] == secondary_url

    invalid = client.patch(
        f"/api/v1/admin/products/{response.json()['id']}",
        headers=headers,
        json={"primary_image_url": "javascript:alert(1)"},
    )
    assert invalid.status_code == 422


def test_product_quality_information_is_saved_and_returned(
    client, db_session, product_sequence_values
) -> None:
    headers = create_admin(client, db_session)
    product = create_product(
        client,
        headers,
        quality_information="Premium grade",
        product_quality="premium",
        net_weight="250 g",
        packaging_information="Sealed pouch",
    )

    assert product["quality_information"] == "Premium grade"
    assert product["product_quality"] == "premium"
    assert product["net_weight"] == "250 g"
    assert product["packaging_information"] == "Sealed pouch"

    updated = client.patch(
        f"/api/v1/admin/products/{product['id']}",
        headers=headers,
        json={
            "quality_information": "Premium grade, independently inspected",
            "product_quality": "standard",
            "net_weight": "300 g",
            "packaging_information": "Recyclable carton",
        },
    )

    assert updated.status_code == 200
    assert updated.json()["quality_information"] == (
        "Premium grade, independently inspected"
    )
    assert updated.json()["product_quality"] == "standard"
    assert updated.json()["net_weight"] == "300 g"
    assert updated.json()["packaging_information"] == "Recyclable carton"
    invalid_quality = client.patch(
        f"/api/v1/admin/products/{product['id']}",
        headers=headers,
        json={"product_quality": "unknown"},
    )
    assert invalid_quality.status_code == 422


@pytest.mark.parametrize(
    ("weight", "expected"),
    [
        ("25 kg", "25 kg"),
        ("250 g", "250 g"),
        ("500 mg", "500 mg"),
        ("2 l", "2 L"),
        ("750 ml", "750 ml"),
    ],
)
def test_product_net_weight_accepts_positive_supported_units(
    client, db_session, product_sequence_values, weight, expected
) -> None:
    headers = create_admin(client, db_session)
    product = create_product(client, headers, net_weight=weight)

    assert product["net_weight"] == expected


def test_product_net_weight_rejects_nonpositive_or_unsupported_values(
    client, db_session, product_sequence_values
) -> None:
    headers = create_admin(client, db_session)
    product = create_product(client, headers, net_weight="25 kg")

    for invalid_weight in ("0 kg", "-1 g", "2 lb", "text"):
        response = client.patch(
            f"/api/v1/admin/products/{product['id']}",
            headers=headers,
            json={"net_weight": invalid_weight},
        )
        assert response.status_code == 422


def test_product_registration_rejects_nonpositive_net_weight(
    client, db_session, product_sequence_values
) -> None:
    headers = create_admin(client, db_session)
    existing = create_product(client, headers)
    image = BytesIO()
    Image.new("RGB", (4, 4), color="white").save(image, format="PNG")

    response = client.post(
        "/api/v1/admin/products",
        headers=headers,
        data={
            "name": "Invalid weight product",
            "brand": "Test brand",
            "category_id": existing["category"]["id"],
            "manufacturer_id": existing["manufacturer"]["id"],
            "country_of_origin": "Test country",
            "net_weight": "0 g",
        },
        files={"file": ("product.png", image.getvalue(), "image/png")},
    )

    assert response.status_code == 422


def test_product_edit_without_packaging_field_preserves_legacy_values(
    client, db_session, product_sequence_values
) -> None:
    headers = create_admin(client, db_session)
    product = create_product(
        client,
        headers,
        net_weight="25 kg",
        packaging_information="Legacy packaging details",
    )

    updated = client.patch(
        f"/api/v1/admin/products/{product['id']}",
        headers=headers,
        json={"name": "Edited without changing weight or packaging"},
    )

    assert updated.status_code == 200
    assert updated.json()["net_weight"] == "25 kg"
    assert updated.json()["packaging_information"] == "Legacy packaging details"


@pytest.mark.parametrize("quality", ["premium", "high", "standard", "low", "poor"])
def test_product_quality_accepts_only_the_five_catalog_values(
    client, db_session, product_sequence_values, quality
) -> None:
    headers = create_admin(client, db_session)
    product = create_product(client, headers, product_quality=quality)

    assert product["product_quality"] == quality


def test_product_update_preserves_assigned_inactive_select_options(
    client, db_session, product_sequence_values
) -> None:
    headers = create_admin(client, db_session)
    product = create_product(client, headers)
    importer_response = client.post(
        "/api/v1/admin/products/importers",
        headers=headers,
        json={"name": f"Importer {uuid4().hex[:8]}", "country": "Test country"},
    )
    assert importer_response.status_code == 201
    importer_id = importer_response.json()["id"]
    linked_product = client.patch(
        f"/api/v1/admin/products/{product['id']}",
        headers=headers,
        json={"importer_id": importer_id},
    )
    assert linked_product.status_code == 200

    category = db_session.get(ProductCategory, UUID(product["category"]["id"]))
    manufacturer = db_session.get(Manufacturer, UUID(product["manufacturer"]["id"]))
    importer = db_session.get(Importer, UUID(importer_id))
    assert category is not None
    assert manufacturer is not None
    assert importer is not None
    category.is_active = False
    manufacturer.is_active = False
    importer.is_active = False
    db_session.commit()

    updated = client.patch(
        f"/api/v1/admin/products/{product['id']}",
        headers=headers,
        json={
            "name": "Updated with archived references",
            "category_id": product["category"]["id"],
            "manufacturer_id": product["manufacturer"]["id"],
            "importer_id": importer_id,
        },
    )

    assert updated.status_code == 200
    assert updated.json()["category"]["id"] == product["category"]["id"]
    assert updated.json()["manufacturer"]["id"] == product["manufacturer"]["id"]
    assert updated.json()["importer"]["id"] == importer_id


def test_batch_quality_select_values_match_database_status_contract(
    client, db_session, product_sequence_values
) -> None:
    headers = create_admin(client, db_session)
    product = create_product(client, headers)
    batch = ProductBatch(
        product_id=UUID(product["id"]),
        batch_code=f"QUALITY-{uuid4().hex[:8]}",
        quantity=1,
    )
    db_session.add(batch)
    db_session.commit()

    updated = client.patch(
        f"/api/v1/admin/products/batches/{batch.id}",
        headers=headers,
        json={"quality_status": "PASSED", "inspection_status": "PENDING"},
    )
    invalid = client.patch(
        f"/api/v1/admin/products/batches/{batch.id}",
        headers=headers,
        json={"quality_status": "GOOD"},
    )

    assert updated.status_code == 200
    assert updated.json()["quality_status"] == "PASSED"
    assert updated.json()["inspection_status"] == "PENDING"
    assert invalid.status_code == 422


def test_product_qr_printing_uses_inclusive_local_qr_registration_dates_and_admin_auth(
    client, db_session, test_settings, product_sequence_values
) -> None:
    headers = create_admin(client, db_session)
    product = create_product(client, headers)
    qr_code = db_session.scalar(
        select(ProductQrCode).where(ProductQrCode.product_id == UUID(product["id"]))
    )
    assert qr_code is not None
    product_record = db_session.get(Product, UUID(product["id"]))
    assert product_record is not None
    product_record.approval_status = "DRAFT"
    qr_code.qr_active = False
    qr_code.created_at = datetime(2026, 1, 1, 20, 59, tzinfo=UTC)
    db_session.commit()

    params = {
        "from_date": "2026-01-01",
        "to_date": "2026-01-01",
        "category_id": product["category"]["id"],
        "manufacturer_id": product["manufacturer"]["id"],
        "product_search": product["serial_number"],
    }
    records = client.get(
        "/api/v1/admin/product-qr-printing/records",
        headers=headers,
        params=params,
    )
    assert records.status_code == 200
    assert len(records.json()) == 1
    assert records.json()[0]["qr_id"] == str(qr_code.id)
    assert records.json()[0]["product_id"] == product["id"]
    assert records.json()[0]["serial_number"] == product["serial_number"]
    assert records.json()[0]["qr_active"] is False
    assert records.json()[0]["registered_at"].startswith("2026-01-01T20:59:00")

    no_matches = client.get(
        "/api/v1/admin/product-qr-printing/records",
        headers=headers,
        params={**params, "from_date": "2026-01-02", "to_date": "2026-01-02"},
    )
    assert no_matches.status_code == 200
    assert no_matches.json() == []
    empty_pdf = client.get(
        "/api/v1/admin/product-qr-printing.pdf",
        headers=headers,
        params={**params, "from_date": "2026-01-02", "to_date": "2026-01-02"},
    )
    assert empty_pdf.status_code == 404

    reversed_dates = client.get(
        "/api/v1/admin/product-qr-printing/records",
        headers=headers,
        params={**params, "from_date": "2026-01-02", "to_date": "2026-01-01"},
    )
    assert reversed_dates.status_code == 422

    pdf_response = client.get(
        "/api/v1/admin/product-qr-printing.pdf",
        headers=headers,
        params=params,
    )
    assert pdf_response.status_code == 200
    assert pdf_response.headers["content-type"] == "application/pdf"
    assert pdf_response.content.startswith(b"%PDF")
    assert product["serial_number"].encode() in pdf_response.content

    assert (
        client.get(
            "/api/v1/admin/product-qr-printing/records",
            params=params,
        ).status_code
        == 401
    )
    assert (
        client.get(
            "/api/v1/admin/product-qr-printing.pdf",
            params=params,
        ).status_code
        == 401
    )

    customer_role = Role(name="CUSTOMER", scope="CUSTOMER")
    customer = User(
        username=f"qr-print-customer-{uuid4().hex[:8]}",
        password_hash=hash_password(ADMIN_PASSWORD),
        roles=[customer_role],
    )
    db_session.add(customer)
    db_session.flush()
    customer_session = AuthSession(
        user_id=customer.id,
        expires_at=datetime.now(UTC) + timedelta(days=1),
    )
    db_session.add(customer_session)
    db_session.commit()
    customer_token, _ = create_access_token(customer.id, customer_session.id, test_settings)
    forbidden = client.get(
        "/api/v1/admin/product-qr-printing/records",
        headers={"Authorization": f"Bearer {customer_token}"},
        params=params,
    )
    assert forbidden.status_code == 403
    forbidden_pdf = client.get(
        "/api/v1/admin/product-qr-printing.pdf",
        headers={"Authorization": f"Bearer {customer_token}"},
        params=params,
    )
    assert forbidden_pdf.status_code == 403


def test_bulk_product_qr_printing_exports_all_matching_records_across_page_counts(
    client, db_session, test_settings
) -> None:
    headers = create_admin(client, db_session)
    admin = db_session.scalar(select(User).where(User.username.startswith("stage2-admin-")))
    assert admin is not None
    categories = [
        ProductCategory(name=f"QA_BULK_CATEGORY_{index}_{uuid4().hex[:6]}")
        for index in range(2)
    ]
    manufacturers = [
        Manufacturer(name=f"QA_BULK_MANUFACTURER_{index}_{uuid4().hex[:6]}")
        for index in range(2)
    ]
    db_session.add_all([*categories, *manufacturers])
    db_session.flush()

    registration_days = [1, *([2] * 11), 3, *([4] * 11), *([5] * 77)]
    products = []
    qr_codes = []
    for index, day in enumerate(registration_days):
        product_id = uuid4()
        token = f"QA_BULK_QR_TOKEN_{index:03}"
        registered_at = datetime(2026, 1, day, 12, tzinfo=UTC) + timedelta(seconds=index)
        products.append(
            Product(
                id=product_id,
                name=f"QA_BULK_PRODUCT_{index:03}",
                product_code=f"QA-BULK-CODE-{index:03}",
                serial_number=f"QA-BULK-SERIAL-{index:03}",
                brand="QA_BULK",
                category_id=categories[index % 2].id,
                manufacturer_id=manufacturers[index % 2].id,
                created_by_user_id=admin.id,
                approval_status="APPROVED",
                is_active=True,
                created_at=registered_at,
            )
        )
        qr_codes.append(
            ProductQrCode(
                product_id=product_id,
                token_hash=hash_verification_token(token),
                image_path=save_qr_image(token, product_id, test_settings),
                qr_active=True,
                created_at=registered_at,
            )
        )
    db_session.add_all([*products, *qr_codes])
    db_session.commit()

    expected_ranges = [
        ("2026-01-01", "2026-01-01", 1, 1),
        ("2026-01-01", "2026-01-02", 12, 1),
        ("2026-01-01", "2026-01-03", 13, 2),
        ("2026-01-01", "2026-01-04", 24, 2),
        ("2026-01-01", "2026-01-31", 101, 9),
    ]
    for start_date, end_date, expected_count, expected_pages in expected_ranges:
        params = {"from_date": start_date, "to_date": end_date}
        records = client.get(
            "/api/v1/admin/product-qr-printing/records",
            headers=headers,
            params=params,
        )
        assert records.status_code == 200
        record_items = records.json()
        assert len(record_items) == expected_count
        assert len({item["serial_number"] for item in record_items}) == expected_count
        assert len({item["qr_id"] for item in record_items}) == expected_count
        assert "token_hash" not in record_items[0]
        assert record_items[0]["serial_number"] == f"QA-BULK-SERIAL-{expected_count - 1:03}"

        pdf_response = client.get(
            "/api/v1/admin/product-qr-printing.pdf",
            headers=headers,
            params=params,
        )
        assert pdf_response.status_code == 200
        assert len(re.findall(rb"/Type\s*/Page\b", pdf_response.content)) == expected_pages
        for item in record_items:
            assert pdf_response.content.count(item["serial_number"].encode()) == 1

    single_category = client.get(
        "/api/v1/admin/product-qr-printing/records",
        headers=headers,
        params={
            "from_date": "2026-01-01",
            "to_date": "2026-01-31",
            "category_id": str(categories[0].id),
        },
    )
    single_manufacturer = client.get(
        "/api/v1/admin/product-qr-printing/records",
        headers=headers,
        params={
            "from_date": "2026-01-01",
            "to_date": "2026-01-31",
            "manufacturer_id": str(manufacturers[1].id),
        },
    )
    assert len(single_category.json()) == 51
    assert len(single_manufacturer.json()) == 50


def test_product_detail_includes_registered_prices_and_quality_inspections(
    client, db_session, product_sequence_values
) -> None:
    headers = create_admin(client, db_session)
    product = create_product(client, headers)
    batch = ProductBatch(
        product_id=UUID(product["id"]),
        batch_code="DETAIL-BATCH",
        quantity=2,
    )
    db_session.add(batch)
    db_session.flush()
    db_session.add_all(
        [
            ProductPrice(
                product_id=UUID(product["id"]),
                official_mrp=12.50,
                currency="USD",
                effective_from=datetime.now(UTC),
            ),
            QualityInspection(
                product_id=UUID(product["id"]),
                batch_id=batch.id,
                result="PASS",
                notes="Admin-only inspection note",
            ),
        ]
    )
    db_session.commit()

    response = client.get(f"/api/v1/admin/products/{product['id']}", headers=headers)

    assert response.status_code == 200
    price = response.json()["prices"][0]
    assert price["price_type"] == "MAXIMUM_RETAIL"
    assert price["official_mrp"] == "12.50"
    assert price["currency"] == "USD"
    assert price["effective_from"]
    assert price["effective_until"] is None
    assert price["status"] == "ACTIVE"
    inspection = response.json()["inspections"][0]
    assert inspection["batch_code"] == "DETAIL-BATCH"
    assert inspection["result"] == "PASS"
    assert inspection["notes"] == "Admin-only inspection note"


def test_product_qr_generation_is_idempotent_and_fills_missing_legacy_qr(
    client, db_session, test_settings, tmp_path, product_sequence_values
) -> None:
    test_settings.media_storage_dir = tmp_path
    headers = create_admin(client, db_session)
    product = create_product(client, headers)

    existing_qr = db_session.scalar(
        select(ProductQrCode).where(ProductQrCode.product_id == UUID(product["id"]))
    )
    assert existing_qr is not None
    original_qr_id = existing_qr.id

    idempotent = client.post(
        f"/api/v1/admin/products/{product['id']}/qr",
        headers=headers,
    )
    assert idempotent.status_code == 200
    assert idempotent.json()["qr_generated"] is True
    assert idempotent.json()["qr_active"] is False
    assert db_session.scalar(select(ProductQrCode.id)) == original_qr_id

    db_session.delete(existing_qr)
    db_session.commit()
    generated = client.post(
        f"/api/v1/admin/products/{product['id']}/qr",
        headers=headers,
    )
    credentials = db_session.scalars(
        select(ProductQrCode).where(ProductQrCode.product_id == UUID(product["id"]))
    ).all()

    assert generated.status_code == 200
    assert generated.json()["qr_generated"] is True
    assert generated.json()["qr_active"] is False
    assert len(credentials) == 1
    assert credentials[0].token_hash != existing_qr.token_hash
    assert (tmp_path / credentials[0].image_path).is_file()


def test_batches_issue_inactive_qrs_until_approval_then_download_and_revoke(
    client, db_session, test_settings, tmp_path, product_sequence_values
) -> None:
    test_settings.media_storage_dir = tmp_path
    headers = create_admin(client, db_session)
    product = create_product(client, headers)

    created_batch = client.post(
        f"/api/v1/admin/products/{product['id']}/batches",
        headers=headers,
        json={
            "batch_code": "BATCH-QR-01",
            "manufacture_date": date.today().isoformat(),
            "quantity": 2,
            "serial_numbers": ["PACKAGE-QR-001", "PACKAGE-QR-002"],
        },
    )
    assert created_batch.status_code == 201
    serial = created_batch.json()["serials"][0]
    assert serial["qr_active"] is False
    assert serial["qr_download_url"] is None
    duplicate_within_batch = client.post(
        f"/api/v1/admin/products/{product['id']}/batches",
        headers=headers,
        json={
            "batch_code": "BATCH-DUPLICATE-IN-BATCH",
            "quantity": 2,
            "serial_numbers": ["DUPLICATE-SERIAL", "DUPLICATE-SERIAL"],
        },
    )
    duplicate_existing_serial = client.post(
        f"/api/v1/admin/products/{product['id']}/batches",
        headers=headers,
        json={
            "batch_code": "BATCH-DUPLICATE-EXISTING",
            "quantity": 1,
            "serial_numbers": ["PACKAGE-QR-001"],
        },
    )
    assert duplicate_within_batch.status_code == 422
    assert duplicate_existing_serial.status_code == 409

    submit = client.post(
        f"/api/v1/admin/products/{product['id']}/approval",
        headers=headers,
        json={"action": "SUBMIT"},
    )
    assert submit.status_code == 200
    approve = client.post(
        f"/api/v1/admin/products/{product['id']}/approval",
        headers=headers,
        json={"action": "APPROVE", "note": "Approval test"},
    )
    assert approve.status_code == 200
    assert all(package["qr_active"] for package in approve.json()["batches"][0]["serials"])
    assert approve.json()["qr_active"] is True

    stored_serial = db_session.scalar(
        select(ProductSerial).where(ProductSerial.serial_number == "PACKAGE-QR-001")
    )
    stored_serials = db_session.scalars(
        select(ProductSerial).where(
            ProductSerial.batch_id
            == db_session.scalar(
                select(ProductBatch.id).where(ProductBatch.batch_code == "BATCH-QR-01")
            )
        )
    ).all()
    assert stored_serial is not None
    assert stored_serial.product.id == UUID(product["id"])
    assert stored_serial in stored_serial.product.serials
    assert len({package.qr_token_hash for package in stored_serials}) == 2
    assert len(stored_serial.qr_token_hash) == 64
    assert stored_serial.qr_image_path is not None
    assert (tmp_path / stored_serial.qr_image_path).is_file()
    qr_response = client.get(
        f"/api/v1/admin/serials/{stored_serial.id}/qr.png",
        headers=headers,
    )
    label_response = client.get(
        f"/api/v1/admin/products/{product['id']}/qr-labels.pdf",
        headers=headers,
    )
    product_qr_response = client.get(
        f"/api/v1/admin/products/{product['id']}/qr.png",
        headers=headers,
    )
    product_qr_list = client.get("/api/v1/admin/product-qrs", headers=headers)
    serial_list = client.get(
        f"/api/v1/admin/serials?product_id={product['id']}",
        headers=headers,
    )
    batch_list = client.get("/api/v1/admin/products/batches", headers=headers)
    assert qr_response.status_code == 200
    assert qr_response.headers["content-type"] == "image/png"
    assert label_response.status_code == 200
    assert label_response.content.startswith(b"%PDF")
    assert product_qr_response.status_code == 200
    assert product_qr_response.headers["content-type"] == "image/png"
    assert product_qr_list.status_code == 200
    assert product_qr_list.json()[0]["serial_number"] == product["serial_number"]
    assert serial_list.status_code == 200
    assert len(serial_list.json()) == 2
    assert {item["product_code"] for item in serial_list.json()} == {product["product_code"]}
    assert batch_list.status_code == 200
    assert batch_list.json()[0]["batch_code"] == "BATCH-QR-01"
    assert batch_list.json()[0]["manufacturer_name"] == product["manufacturer"]["name"]
    assert batch_list.json()[0]["created_at"]

    revoked_product_qr = client.post(
        f"/api/v1/admin/products/{product['id']}/qr/revoke",
        headers=headers,
        json={"reason": "Test revocation"},
    )
    assert revoked_product_qr.status_code == 200
    assert revoked_product_qr.json()["qr_active"] is False
    assert revoked_product_qr.json()["qr_revoked_at"] is not None

    suspended = client.post(
        f"/api/v1/admin/products/{product['id']}/approval",
        headers=headers,
        json={"action": "SUSPEND"},
    )
    revoked_qr = client.get(
        f"/api/v1/admin/serials/{stored_serial.id}/qr.png",
        headers=headers,
    )
    db_session.refresh(stored_serial)
    assert suspended.status_code == 200
    assert suspended.json()["approval_status"] == "SUSPENDED"
    assert revoked_qr.status_code == 404
    assert stored_serial.qr_active is False


def test_generate_missing_batch_serials_preserves_existing_and_is_idempotent(
    client, db_session, test_settings, tmp_path, product_sequence_values
) -> None:
    test_settings.media_storage_dir = tmp_path
    headers = create_admin(client, db_session)
    product = create_product(client, headers)
    created_batch = client.post(
        f"/api/v1/admin/products/{product['id']}/batches",
        headers=headers,
        json={
            "batch_code": "BATCH-GAP-01",
            "quantity": 3,
            "serial_numbers": ["KEEP-001", "REMOVE-002", "KEEP-003"],
        },
    )
    assert created_batch.status_code == 201
    batch_id = UUID(created_batch.json()["id"])
    removed_serial = db_session.scalar(
        select(ProductSerial).where(ProductSerial.serial_number == "REMOVE-002")
    )
    assert removed_serial is not None
    db_session.delete(removed_serial)
    db_session.commit()
    existing_serials = set(
        db_session.scalars(
            select(ProductSerial.serial_number).where(ProductSerial.batch_id == batch_id)
        )
    )

    generated = client.post(
        f"/api/v1/admin/products/batches/{batch_id}/serials/generate-missing",
        headers=headers,
    )
    after_first_run = set(
        db_session.scalars(
            select(ProductSerial.serial_number).where(ProductSerial.batch_id == batch_id)
        )
    )
    rerun = client.post(
        f"/api/v1/admin/products/batches/{batch_id}/serials/generate-missing",
        headers=headers,
    )
    after_second_run = set(
        db_session.scalars(
            select(ProductSerial.serial_number).where(ProductSerial.batch_id == batch_id)
        )
    )

    assert generated.status_code == 200
    assert generated.json()["serial_count"] == 3
    assert existing_serials <= after_first_run
    assert len(after_first_run) == 3
    assert rerun.status_code == 200
    assert rerun.json()["serial_count"] == 3
    assert after_second_run == after_first_run
    assert client.post(
        f"/api/v1/admin/products/batches/{batch_id}/serials/generate-missing"
    ).status_code == 401


def test_product_image_upload_validates_and_stores_decoded_images(
    client, db_session, test_settings, tmp_path, product_sequence_values
) -> None:
    test_settings.media_storage_dir = tmp_path
    headers = create_admin(client, db_session)
    product = create_product(client, headers)
    stored_product = db_session.get(Product, UUID(product["id"]))
    assert stored_product is not None
    original_image_path = stored_product.image_path
    assert original_image_path is not None
    assert (tmp_path / original_image_path).is_file()

    rejected = client.post(
        f"/api/v1/admin/products/{product['id']}/image",
        headers=headers,
        files={"file": ("not-an-image.txt", b"not an image", "text/plain")},
    )
    assert stored_product.image_path == original_image_path
    assert (tmp_path / original_image_path).is_file()
    image = BytesIO()
    Image.new("RGB", (4, 4), color="white").save(image, format="PNG")
    mismatched_metadata = client.post(
        f"/api/v1/admin/products/{product['id']}/image",
        headers=headers,
        files={"file": ("product.jpg", image.getvalue(), "image/jpeg")},
    )
    accepted = client.post(
        f"/api/v1/admin/products/{product['id']}/image",
        headers=headers,
        files={"file": ("product.png", image.getvalue(), "image/png")},
    )
    db_session.expire_all()
    stored_product = db_session.get(Product, UUID(product["id"]))
    anonymous_image = client.get(f"/api/v1/admin/products/{product['id']}/image")
    admin_image = client.get(
        f"/api/v1/admin/products/{product['id']}/image",
        headers=headers,
    )
    unpublished_public_image = client.get(
        f"/api/v1/public/products/{product['id']}/image"
    )

    assert rejected.status_code == 415
    assert mismatched_metadata.status_code == 415
    assert accepted.status_code == 200
    assert accepted.json()["has_image"] is True
    assert stored_product is not None
    assert stored_product.image_path != original_image_path
    assert anonymous_image.status_code == 401
    assert admin_image.status_code == 200
    assert admin_image.headers["content-type"] == "image/png"
    assert unpublished_public_image.status_code == 404
    assert stored_product.image_path is not None
    assert (tmp_path / stored_product.image_path).is_file()
    assert not (tmp_path / original_image_path).exists()
    stored_product.approval_status = "APPROVED"
    db_session.commit()

    published_public_image = client.get(
        f"/api/v1/public/products/{product['id']}/image"
    )
    assert published_public_image.status_code == 200
    assert published_public_image.headers["content-type"] == "image/png"
    for product_status in ("SUSPENDED", "RECALLED"):
        stored_product.approval_status = product_status
        db_session.commit()
        warning_state_image = client.get(
            f"/api/v1/public/products/{product['id']}/image"
        )
        assert warning_state_image.status_code == 200


def test_removing_shared_product_image_preserves_other_references(
    client, db_session, test_settings, product_sequence_values
) -> None:
    headers = create_admin(client, db_session)
    original_product = create_product(client, headers)
    shared_product = create_product(client, headers)
    original_record = db_session.get(Product, UUID(original_product["id"]))
    shared_record = db_session.get(Product, UUID(shared_product["id"]))
    assert original_record is not None and shared_record is not None
    shared_path = original_record.image_path
    assert shared_path is not None
    shared_record.image_path = shared_path
    db_session.commit()
    stored_file = test_settings.media_storage_dir / shared_path
    assert stored_file.is_file()

    removed = client.delete(
        f"/api/v1/admin/products/{original_product['id']}/image",
        headers=headers,
    )
    db_session.expire_all()
    shared_record = db_session.get(Product, UUID(shared_product["id"]))
    assert removed.status_code == 204
    assert shared_record is not None and shared_record.image_path == shared_path
    assert stored_file.is_file()
    assert client.get(
        f"/api/v1/admin/products/{shared_product['id']}/image",
        headers=headers,
    ).status_code == 200

    removed_last_reference = client.delete(
        f"/api/v1/admin/products/{shared_product['id']}/image",
        headers=headers,
    )
    assert removed_last_reference.status_code == 204
    assert not stored_file.exists()


def test_product_identifier_generation_requires_postgresql_sequences(db_session) -> None:
    with pytest.raises(HTTPException) as error:
        next_product_sequence_value(db_session, "product_code_seq")

    assert error.value.status_code == 503
