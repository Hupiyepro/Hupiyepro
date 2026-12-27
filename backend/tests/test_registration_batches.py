import json
import re
from datetime import UTC, datetime, timedelta
from io import BytesIO
from uuid import UUID, uuid4

import pytest
from fastapi import HTTPException
from PIL import Image
from sqlalchemy import func, select

from app.models import (
    AuditLog,
    AuthSession,
    CustomerProfile,
    Product,
    ProductApprovalHistory,
    ProductBatch,
    ProductPrice,
    ProductQrCode,
    ProductScan,
    ProductSerial,
    RegistrationBatch,
    Role,
    User,
)
from app.qr_codes import hash_verification_token
from app.security import create_access_token, hash_password

ADMIN_PASSWORD = "Strong-government-password-41"


@pytest.fixture
def product_sequences(monkeypatch):
    values = {"product_code_seq": 0, "product_serial_seq": 0}

    def next_value(_db_session, sequence_name):
        values[sequence_name] += 1
        return values[sequence_name]

    monkeypatch.setattr("app.api.v1.registration_batches.next_product_sequence_value", next_value)
    monkeypatch.setattr("app.api.v1.products.next_product_sequence_value", next_value)
    return values


def create_admin(client, db_session):
    role = db_session.scalar(select(Role).where(Role.name == "ADMIN_GOVERNMENT"))
    if role is None:
        role = Role(name="ADMIN_GOVERNMENT", is_super_admin=True)
        db_session.add(role)
    username = f"batch-admin-{uuid4().hex[:12]}"
    db_session.add(User(username=username, password_hash=hash_password(ADMIN_PASSWORD), roles=[role]))
    db_session.commit()
    response = client.post(
        "/api/v1/auth/login",
        json={"username": username, "password": ADMIN_PASSWORD},
    )
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def create_catalog_records(client, headers):
    category = client.post(
        "/api/v1/admin/products/categories",
        headers=headers,
        json={"name": f"Batch category {uuid4().hex[:8]}"},
    )
    manufacturer = client.post(
        "/api/v1/admin/products/manufacturers",
        headers=headers,
        json={"name": f"Batch manufacturer {uuid4().hex[:8]}"},
    )
    assert category.status_code == 201
    assert manufacturer.status_code == 201
    return category.json()["id"], manufacturer.json()["id"]


def image_bytes():
    image = BytesIO()
    Image.new("RGB", (8, 8), color="white").save(image, format="PNG")
    return image.getvalue()


def create_batch_request(
    client,
    headers,
    category_id,
    manufacturer_id,
    count,
    *,
    batch_number=None,
    importer_name="Batch test importer",
    submitted_by_user_id=None,
    products=None,
    file_count=None,
    total_quantity=None,
):
    products = products or [
        {
            "name": f"Batch product {index + 1}",
            "brand": f"Batch brand {index + 1}",
            "country_of_origin": "Somalia",
            "description": "Registered by the batch test",
            "quality_information": "Inspection pending",
            "max_allowed_selling_price": "12.50",
            "currency": "SOS",
        }
        for index in range(count)
    ]
    image_count = file_count if file_count is not None else sum(
        "existing_product_id" not in product for product in products
    )
    files = [
        ("files", (f"product-{index}.png", image_bytes(), "image/png"))
        for index in range(image_count)
    ]
    batch_payload = {
        "batch_number": batch_number or f"QA-{uuid4().hex[:10]}",
        "name": "Batch test",
        "importer_name": importer_name,
        "submitted_by_user_id": str(submitted_by_user_id) if submitted_by_user_id else None,
        "category_id": category_id,
        "manufacturer_id": manufacturer_id,
        "registration_date": "2026-12-01",
        "notes": "Transaction test batch",
    }
    if total_quantity is not None:
        batch_payload["total_quantity"] = total_quantity
    data = {
        "batch_json": json.dumps(batch_payload),
        "products_json": json.dumps(products),
    }
    return client.post(
        "/api/v1/admin/product-registration-batches",
        headers=headers,
        data=data,
        files=files or None,
    )


@pytest.mark.parametrize("product_count", [1, 10, 12, 13, 24, 25, 100])
def test_registration_batch_generates_distinct_product_records_and_correct_pdf_pages(
    client, db_session, test_settings, product_sequences, product_count
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)

    response = create_batch_request(
        client, headers, category_id, manufacturer_id, product_count
    )

    assert response.status_code == 201, response.text
    result = response.json()
    assert result["total_product_count"] == product_count
    assert len(result["products"]) == product_count
    assert len({product["id"] for product in result["products"]}) == product_count
    assert len({product["product_code"] for product in result["products"]}) == product_count
    assert len({product["serial_number"] for product in result["products"]}) == product_count
    assert all(product["product_code"].startswith("HP-PRD-") for product in result["products"])
    assert all(product["serial_number"].startswith("HP-") for product in result["products"])
    assert all(product["qr_generated"] and not product["qr_active"] for product in result["products"])
    assert all(product["image_url"] for product in result["products"])
    assert all(not product["printable"] for product in result["products"])
    assert all(
        any("not approved" in issue for issue in product["printability_issues"])
        for product in result["products"]
    )

    batch_id = UUID(result["id"])
    product_qrs = [
        db_session.scalar(
            select(ProductQrCode).where(ProductQrCode.product_id == UUID(product["id"]))
        )
        for product in result["products"]
    ]
    assert len({qr.token_hash for qr in product_qrs}) == product_count
    assert len({qr.image_path for qr in product_qrs}) == product_count
    products = db_session.scalars(
        select(Product).where(Product.registration_batch_id == batch_id)
    ).all()
    assert len(products) == product_count
    for product in products:
        product_qr = db_session.scalar(
            select(ProductQrCode).where(ProductQrCode.product_id == product.id)
        )
        inventory_batch = db_session.scalar(
            select(ProductBatch).where(
                ProductBatch.product_id == product.id,
                ProductBatch.batch_code == result["batch_number"],
            )
        )
        assert product_qr is not None
        assert inventory_batch is not None
        product_serial = db_session.scalar(
            select(ProductSerial).where(
                ProductSerial.batch_id == inventory_batch.id,
                ProductSerial.serial_number == product.serial_number,
            )
        )
        assert product_serial is not None
        assert product_serial.qr_token_hash == product_qr.token_hash
        assert product_serial.qr_image_path == product_qr.image_path
        assert db_session.scalar(
            select(ProductScan.id).where(
                ProductScan.product_id == product.id,
                ProductScan.scan_type == "SYSTEM_REGISTRATION",
            )
        ) is not None
        assert db_session.scalar(
            select(ProductPrice.id).where(ProductPrice.product_id == product.id)
        ) is not None

    submitted = client.post(
        f"/api/v1/admin/product-registration-batches/{batch_id}/submit",
        headers=headers,
    )
    assert submitted.status_code == 200, submitted.text
    approved = client.post(
        f"/api/v1/admin/product-registration-batches/{batch_id}/approve",
        headers=headers,
    )
    assert approved.status_code == 200, approved.text
    assert all(product["printable"] for product in approved.json()["products"])

    product_ids = [product["id"] for product in result["products"]]
    pdf_response = client.get(
        f"/api/v1/admin/product-registration-batches/{batch_id}/qr-labels.pdf",
        headers=headers,
        params=[("product_ids", product_id) for product_id in product_ids],
    )
    assert pdf_response.status_code == 200, pdf_response.text
    assert pdf_response.headers["content-type"] == "application/pdf"
    expected_pages = (product_count + 11) // 12
    assert len(re.findall(rb"/Type\s*/Page\b", pdf_response.content)) == expected_pages
    for product in result["products"]:
        assert re.search(
            rb"(?<![A-Z0-9])"
            + re.escape(product["serial_number"].encode())
            + rb"(?![A-Z0-9])",
            pdf_response.content,
        )
        assert product["name"].encode() in pdf_response.content
        assert product["product_code"].encode() not in pdf_response.content
    assert db_session.scalar(
        select(func.count()).select_from(AuditLog).where(
            AuditLog.event_type == "product.registration_batch_qr_pdf_generated",
            AuditLog.resource_id == str(batch_id),
        )
    ) == 1


def test_batch_qr_uses_public_verification_and_serial_lookup(
    client, db_session, product_sequences, monkeypatch
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    tokens = iter(["batch-test-token-1", "batch-test-token-2"])
    monkeypatch.setattr(
        "app.api.v1.registration_batches.create_verification_token",
        lambda: next(tokens),
    )

    response = create_batch_request(client, headers, category_id, manufacturer_id, 2)

    assert response.status_code == 201, response.text
    products = response.json()["products"]
    token_by_name = {
        "Batch product 1": "batch-test-token-1",
        "Batch product 2": "batch-test-token-2",
    }
    for product in products:
        token = token_by_name[product["name"]]
        assert db_session.scalar(
            select(ProductSerial.id).where(
                ProductSerial.serial_number == product["serial_number"],
                ProductSerial.qr_token_hash == hash_verification_token(token),
            )
        ) is not None
        submitted = client.post(
            f"/api/v1/admin/products/{product['id']}/approval",
            headers=headers,
            json={"action": "SUBMIT"},
        )
        approved = client.post(
            f"/api/v1/admin/products/{product['id']}/approval",
            headers=headers,
            json={"action": "APPROVE"},
        )
        assert submitted.status_code == 200
        assert approved.status_code == 200
        verified = client.post(
            "/api/v1/public/verify",
            json={"token": token, "request_id": str(uuid4())},
        )
        assert verified.status_code == 200, verified.text
        assert verified.json()["product"]["id"] == product["id"]
        assert verified.json()["product"]["serial_number"] == product["serial_number"]
        assert verified.json()["result"] == "UNDER_INVESTIGATION"
        serial_result = client.get(
            f"/api/v1/public/verify/serial/{product['serial_number']}"
        )
        assert serial_result.status_code == 200, serial_result.text
        assert serial_result.json()["product"]["id"] == product["id"]
        assert serial_result.json()["result"] == "UNDER_INVESTIGATION"


def test_batch_registration_validates_duplicates_and_missing_images_atomically(
    client, db_session, product_sequences
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    product = {
        "name": "Duplicate batch product",
        "brand": "Same brand",
        "country_of_origin": "Somalia",
    }

    duplicate = create_batch_request(
        client,
        headers,
        category_id,
        manufacturer_id,
        2,
        products=[product, product],
    )
    missing_image = create_batch_request(
        client,
        headers,
        category_id,
        manufacturer_id,
        1,
        products=[product],
        file_count=0,
    )
    invalid_product = create_batch_request(
        client,
        headers,
        category_id,
        manufacturer_id,
        1,
        products=[
            {
                "name": "",
                "brand": "Invalid brand",
                "country_of_origin": "Somalia",
            }
        ],
    )

    assert duplicate.status_code == 409
    assert missing_image.status_code == 422
    assert invalid_product.status_code == 422
    assert db_session.scalar(select(func.count()).select_from(RegistrationBatch)) == 0
    assert db_session.scalar(select(func.count()).select_from(Product)) == 0


def test_batch_registration_rolls_back_records_and_images_when_qr_creation_fails(
    client, db_session, test_settings, product_sequences, monkeypatch
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    from app.api.v1 import registration_batches

    save_qr_image = registration_batches.save_qr_image
    calls = 0

    def fail_on_second_qr(token, product_id, settings):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise HTTPException(status_code=500, detail="Simulated QR image failure")
        return save_qr_image(token, product_id, settings)

    monkeypatch.setattr(registration_batches, "save_qr_image", fail_on_second_qr)
    response = create_batch_request(client, headers, category_id, manufacturer_id, 2)

    assert response.status_code == 500
    assert db_session.scalar(select(func.count()).select_from(RegistrationBatch)) == 0
    assert db_session.scalar(select(func.count()).select_from(Product)) == 0
    assert db_session.scalar(select(func.count()).select_from(ProductQrCode)) == 0
    assert not [path for path in test_settings.media_storage_dir.rglob("*") if path.is_file()]


def test_existing_product_can_be_assigned_without_creating_a_duplicate(
    client, db_session, product_sequences
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    image = image_bytes()
    existing = client.post(
        "/api/v1/admin/products",
        headers=headers,
        data={
            "name": "Existing product",
            "brand": "Existing brand",
            "category_id": category_id,
            "manufacturer_id": manufacturer_id,
            "country_of_origin": "Somalia",
        },
        files={"file": ("existing.png", image, "image/png")},
    )
    assert existing.status_code == 201, existing.text
    before_count = db_session.scalar(select(func.count()).select_from(Product))
    headers = create_admin(client, db_session)

    response = create_batch_request(
        client,
        headers,
        category_id,
        manufacturer_id,
        1,
        products=[{"existing_product_id": existing.json()["id"]}],
    )

    assert response.status_code == 201, response.text
    assert response.json()["total_product_count"] == 1
    assert response.json()["products"][0]["id"] == existing.json()["id"]
    assert db_session.scalar(select(func.count()).select_from(Product)) == before_count
    assert db_session.get(Product, UUID(existing.json()["id"])).registration_batch_id == UUID(
        response.json()["id"]
    )
    serial_lookup = client.get(
        f"/api/v1/public/verify/serial/{existing.json()['serial_number']}"
    )
    assert serial_lookup.status_code == 200
    assert serial_lookup.json()["product"]["id"] == existing.json()["id"]


def test_generated_serial_skips_existing_package_serials(
    client, db_session, product_sequences, monkeypatch
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    existing = client.post(
        "/api/v1/admin/products",
        headers=headers,
        data={
            "name": "Existing serial owner",
            "brand": "Serial brand",
            "category_id": category_id,
            "manufacturer_id": manufacturer_id,
            "country_of_origin": "Somalia",
        },
        files={"file": ("serial-owner.png", image_bytes(), "image/png")},
    )
    assert existing.status_code == 201, existing.text
    product = db_session.get(Product, UUID(existing.json()["id"]))
    inventory_batch = ProductBatch(
        product_id=product.id,
        batch_code="LEGACY-PACKAGES",
        quantity=1,
    )
    db_session.add(inventory_batch)
    db_session.flush()
    db_session.add(
        ProductSerial(batch_id=inventory_batch.id, serial_number="HP-77")
    )
    db_session.commit()
    sequence_values = iter([88, 77, 78])

    def colliding_sequence(_db_session, _sequence_name):
        return next(sequence_values)

    monkeypatch.setattr(
        "app.api.v1.registration_batches.next_product_sequence_value",
        colliding_sequence,
    )
    response = create_batch_request(
        client, headers, category_id, manufacturer_id, 1
    )

    assert response.status_code == 201, response.text
    assert response.json()["products"][0]["serial_number"] == "HP-78"


def test_new_product_duplicate_of_existing_catalog_record_is_rejected(
    client, db_session, product_sequences
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    product_values = {
        "name": "Duplicate catalog item",
        "brand": "Catalog brand",
        "country_of_origin": "Somalia",
    }
    existing = client.post(
        "/api/v1/admin/products",
        headers=headers,
        data={
            **product_values,
            "category_id": category_id,
            "manufacturer_id": manufacturer_id,
        },
        files={"file": ("catalog-product.png", image_bytes(), "image/png")},
    )
    assert existing.status_code == 201, existing.text

    duplicate = create_batch_request(
        client, headers, category_id, manufacturer_id, 1, products=[product_values]
    )

    assert duplicate.status_code == 409
    assert "already registered" in duplicate.json()["detail"]
    assert db_session.scalar(select(func.count()).select_from(RegistrationBatch)) == 0


def test_batch_management_filters_and_updates_metadata(
    client, db_session, product_sequences
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    response = create_batch_request(
        client, headers, category_id, manufacturer_id, 1, batch_number="QA-MANAGE-01"
    )
    assert response.status_code == 201, response.text
    batch = response.json()

    manual_status = client.patch(
        f"/api/v1/admin/product-registration-batches/{batch['id']}",
        headers=headers,
        json={
            "name": "Reviewed batch name",
            "importer_name": "Reviewed importer",
            "submitted_by_user_id": batch["submitted_by_user_id"],
            "category_id": category_id,
            "manufacturer_id": manufacturer_id,
            "registration_date": "2026-12-05",
            "notes": "Updated by the batch test",
            "status": "APPROVED",
        },
    )
    updated = client.patch(
        f"/api/v1/admin/product-registration-batches/{batch['id']}",
        headers=headers,
        json={
            "name": "Reviewed batch name",
            "importer_name": "Reviewed importer",
            "submitted_by_user_id": batch["submitted_by_user_id"],
            "category_id": category_id,
            "manufacturer_id": manufacturer_id,
            "registration_date": "2026-12-05",
            "notes": "Updated by the batch test",
        },
    )
    filtered = client.get(
        "/api/v1/admin/product-registration-batches",
        headers=headers,
        params={
            "search": "QA-MANAGE-01",
            "manufacturer_id": manufacturer_id,
            "category_id": category_id,
            "registration_date_from": "2026-12-05",
            "registration_date_to": "2026-12-05",
            "status": "DRAFT",
            "importer_name": "Reviewed importer",
            "submitted_by": "batch-admin",
        },
    )
    product_search = client.get(
        "/api/v1/admin/product-registration-batches",
        headers=headers,
        params={"search": "Batch product 1"},
    )

    assert manual_status.status_code == 409
    assert updated.status_code == 200, updated.text
    assert updated.json()["name"] == "Reviewed batch name"
    assert updated.json()["importer_name"] == "Reviewed importer"
    assert updated.json()["submitted_by_name"].startswith("batch-admin-")
    assert updated.json()["status"] == "DRAFT"
    assert filtered.status_code == 200, filtered.text
    assert [item["id"] for item in filtered.json()] == [batch["id"]]
    assert filtered.json()[0]["draft_products"] == 1
    assert filtered.json()[0]["pending_products"] == 0
    assert product_search.status_code == 200, product_search.text
    assert [item["id"] for item in product_search.json()] == [batch["id"]]


def test_batch_importer_submitter_metadata_and_user_search(
    client, db_session, product_sequences
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    customer_role = db_session.scalar(select(Role).where(Role.name == "CUSTOMER"))
    if customer_role is None:
        customer_role = Role(name="CUSTOMER", scope="CUSTOMER")
        db_session.add(customer_role)
        db_session.flush()
    submitter = User(
        username=f"batch-submitter-{uuid4().hex[:8]}",
        password_hash=hash_password(ADMIN_PASSWORD),
        roles=[customer_role],
        customer_profile=CustomerProfile(display_name="Registered Batch Submitter"),
    )
    db_session.add(submitter)
    db_session.commit()

    created = create_batch_request(
        client,
        headers,
        category_id,
        manufacturer_id,
        1,
        importer_name="Somali Medicines Importer",
        submitted_by_user_id=submitter.id,
    )
    assert created.status_code == 201, created.text
    batch = created.json()
    assert batch["importer_name"] == "Somali Medicines Importer"
    assert batch["submitted_by_user_id"] == str(submitter.id)
    assert batch["submitted_by_name"] == "Registered Batch Submitter"
    assert batch["created_by_username"].startswith("batch-admin-")

    updated = client.patch(
        f"/api/v1/admin/product-registration-batches/{batch['id']}",
        headers=headers,
        json={
            "importer_name": "Somali Medicines Importer Revised",
            "submitted_by_user_id": str(submitter.id),
        },
    )
    importer_filter = client.get(
        "/api/v1/admin/product-registration-batches",
        headers=headers,
        params={"importer_name": "Revised"},
    )
    submitter_filter = client.get(
        "/api/v1/admin/product-registration-batches",
        headers=headers,
        params={"submitted_by": "Registered Batch Submitter"},
    )
    users = client.get(
        "/api/v1/admin/batch-submitters",
        headers=headers,
        params={"search": "Registered Batch Submitter"},
    )

    assert updated.status_code == 200, updated.text
    assert updated.json()["importer_name"] == "Somali Medicines Importer Revised"
    assert updated.json()["submitted_by_name"] == "Registered Batch Submitter"
    assert [item["id"] for item in importer_filter.json()] == [batch["id"]]
    assert [item["id"] for item in submitter_filter.json()] == [batch["id"]]
    assert users.status_code == 200, users.text
    assert users.json()["items"][0]["display_name"] == "Registered Batch Submitter"


def test_batch_importer_name_is_required_and_length_limited(
    client, db_session, product_sequences
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)

    missing = create_batch_request(
        client,
        headers,
        category_id,
        manufacturer_id,
        1,
        importer_name=None,
    )
    excessive = create_batch_request(
        client,
        headers,
        category_id,
        manufacturer_id,
        1,
        importer_name="I" * 181,
    )

    assert missing.status_code == 422
    assert excessive.status_code == 422
    assert db_session.scalar(select(func.count()).select_from(RegistrationBatch)) == 0


def test_direct_batch_total_quantity_matches_product_count_and_cannot_change_after_create(
    client, db_session, product_sequences
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    mismatched = create_batch_request(
        client,
        headers,
        category_id,
        manufacturer_id,
        1,
        total_quantity=2,
    )
    assert mismatched.status_code == 422
    assert "match the number of submitted products" in mismatched.text

    created = create_batch_request(
        client,
        headers,
        category_id,
        manufacturer_id,
        1,
        total_quantity=1,
    )
    assert created.status_code == 201, created.text
    assert created.json()["total_quantity"] == 1

    quantity_update = client.patch(
        f"/api/v1/admin/product-registration-batches/{created.json()['id']}",
        headers=headers,
        json={"total_quantity": 2},
    )
    assert quantity_update.status_code == 409
    assert quantity_update.json()["detail"] == "Batch quantity cannot change after product generation"


def test_batch_approval_requires_submission_and_exposes_history(
    client, db_session, product_sequences
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    created = create_batch_request(client, headers, category_id, manufacturer_id, 2)
    assert created.status_code == 201, created.text
    batch_id = UUID(created.json()["id"])
    assert created.json()["status"] == "DRAFT"
    assert created.json()["draft_products"] == 2
    assert created.json()["pending_products"] == 0

    premature_approval = client.post(
        f"/api/v1/admin/product-registration-batches/{batch_id}/approve",
        headers=headers,
    )
    assert premature_approval.status_code == 200, premature_approval.text
    assert premature_approval.json()["approval_message"] == (
        "Draft products must first be submitted for review."
    )
    assert db_session.scalars(
        select(Product.approval_status).where(Product.registration_batch_id == batch_id)
    ).all() == ["DRAFT", "DRAFT"]

    submitted = client.post(
        f"/api/v1/admin/product-registration-batches/{batch_id}/submit",
        headers=headers,
    )
    assert submitted.status_code == 200, submitted.text
    approved = client.post(
        f"/api/v1/admin/product-registration-batches/{batch_id}/approve",
        headers=headers,
    )
    assert approved.status_code == 200, approved.text

    history = client.get(
        f"/api/v1/admin/product-registration-batches/{batch_id}/approval-history",
        headers=headers,
    )
    assert history.status_code == 200, history.text
    assert sum(item["action"] == "SUBMIT" for item in history.json()) == 2
    assert sum(item["action"] == "APPROVE" for item in history.json()) == 2
    assert all(item["actor_username"].startswith("batch-admin-") for item in history.json())


@pytest.mark.parametrize("product_count", [1, 10, 100])
def test_batch_submit_and_approval_preserve_per_product_history_and_qr_mapping(
    client, db_session, product_sequences, product_count
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    created = create_batch_request(client, headers, category_id, manufacturer_id, product_count)
    assert created.status_code == 201, created.text
    batch = created.json()

    submitted = client.post(
        f"/api/v1/admin/product-registration-batches/{batch['id']}/submit",
        headers=headers,
    )
    assert submitted.status_code == 200, submitted.text
    assert all(product["approval_status"] == "PENDING_REVIEW" for product in submitted.json()["products"])

    before_qrs = {
        product.id: (
            db_session.scalar(select(ProductQrCode).where(ProductQrCode.product_id == product.id)).id,
            db_session.scalar(select(ProductQrCode).where(ProductQrCode.product_id == product.id)).token_hash,
        )
        for product in db_session.scalars(
            select(Product).where(Product.registration_batch_id == UUID(batch["id"]))
        ).all()
    }
    approved = client.post(
        f"/api/v1/admin/product-registration-batches/{batch['id']}/approve",
        headers=headers,
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["status"] == "APPROVED"
    assert approved.json()["approved_products"] == product_count
    assert all(product["approval_status"] == "APPROVED" for product in approved.json()["products"])
    for product_id, (qr_id, token_hash) in before_qrs.items():
        qr = db_session.scalar(select(ProductQrCode).where(ProductQrCode.product_id == product_id))
        assert (qr.id, qr.token_hash, qr.qr_active) == (qr_id, token_hash, True)
        serial = db_session.scalar(
            select(ProductSerial)
            .join(ProductBatch)
            .where(ProductBatch.product_id == product_id)
        )
        assert serial.qr_active is True
        assert db_session.scalar(
            select(ProductApprovalHistory.id).where(
                ProductApprovalHistory.product_id == product_id,
                ProductApprovalHistory.action == "APPROVE",
                ProductApprovalHistory.new_status == "APPROVED",
            )
        ) is not None


def test_batch_approval_is_atomic_when_a_product_image_is_missing(
    client, db_session, product_sequences
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    created = create_batch_request(client, headers, category_id, manufacturer_id, 2)
    assert created.status_code == 201, created.text
    batch_id = UUID(created.json()["id"])
    products = db_session.scalars(
        select(Product)
        .where(Product.registration_batch_id == batch_id)
        .order_by(Product.created_at, Product.id)
    ).all()
    original_image_path = products[1].image_path
    products[1].image_path = None
    db_session.commit()

    submitted = client.post(
        f"/api/v1/admin/product-registration-batches/{batch_id}/submit",
        headers=headers,
    )
    assert submitted.status_code == 409
    assert products[1].product_code in submitted.json()["detail"]
    assert db_session.scalars(
        select(Product.approval_status).where(Product.registration_batch_id == batch_id)
    ).all() == ["DRAFT", "DRAFT"]

    products[1].image_path = original_image_path
    db_session.commit()
    submitted = client.post(
        f"/api/v1/admin/product-registration-batches/{batch_id}/submit",
        headers=headers,
    )
    assert submitted.status_code == 200, submitted.text
    selected = client.post(
        f"/api/v1/admin/product-registration-batches/{batch_id}/approve-selected",
        headers=headers,
        json={"product_ids": [str(products[0].id)]},
    )
    assert selected.status_code == 200, selected.text
    products[1].image_path = None
    db_session.commit()

    approved = client.post(
        f"/api/v1/admin/product-registration-batches/{batch_id}/approve",
        headers=headers,
    )
    assert approved.status_code == 409
    assert "no products were changed" in approved.json()["detail"]
    assert db_session.scalars(
        select(Product.approval_status)
        .where(Product.registration_batch_id == batch_id)
        .order_by(Product.created_at, Product.id)
    ).all() == ["APPROVED", "PENDING_REVIEW"]


def test_batch_approval_skips_approved_and_repeated_approval_is_idempotent(
    client, db_session, product_sequences
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    created = create_batch_request(client, headers, category_id, manufacturer_id, 3)
    assert created.status_code == 201, created.text
    batch_id = UUID(created.json()["id"])
    base_url = f"/api/v1/admin/product-registration-batches/{batch_id}"

    submitted = client.post(f"{base_url}/submit", headers=headers)
    assert submitted.status_code == 200, submitted.text
    product_ids = [product["id"] for product in submitted.json()["products"]]
    already_approved = client.post(
        f"{base_url}/approve-selected",
        headers=headers,
        json={"product_ids": [product_ids[0]]},
    )
    assert already_approved.status_code == 200, already_approved.text

    approved_pending = client.post(f"{base_url}/approve", headers=headers)
    assert approved_pending.status_code == 200, approved_pending.text
    assert approved_pending.json()["status"] == "APPROVED"
    assert approved_pending.json()["approved_products"] == 3
    assert "Approved 2 pending-review products." in approved_pending.json()["approval_message"]
    assert "1 already-approved product was left unchanged." in approved_pending.json()["approval_message"]

    approval_history_count = db_session.scalar(
        select(func.count()).select_from(ProductApprovalHistory).where(
            ProductApprovalHistory.product_id.in_([UUID(product_id) for product_id in product_ids]),
            ProductApprovalHistory.action == "APPROVE",
        )
    )
    repeated = client.post(f"{base_url}/approve", headers=headers)
    assert repeated.status_code == 200, repeated.text
    assert repeated.json()["approval_message"] == "This batch is already fully approved."
    assert repeated.json()["status"] == "APPROVED"
    assert db_session.scalar(
        select(func.count()).select_from(ProductApprovalHistory).where(
            ProductApprovalHistory.product_id.in_([UUID(product_id) for product_id in product_ids]),
            ProductApprovalHistory.action == "APPROVE",
        )
    ) == approval_history_count == 3


def test_batch_approval_skips_suspended_and_recalled_products(
    client, db_session, product_sequences
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    created = create_batch_request(client, headers, category_id, manufacturer_id, 3)
    assert created.status_code == 201, created.text
    batch_id = UUID(created.json()["id"])
    submitted = client.post(
        f"/api/v1/admin/product-registration-batches/{batch_id}/submit",
        headers=headers,
    )
    assert submitted.status_code == 200, submitted.text
    products = db_session.scalars(
        select(Product)
        .where(Product.registration_batch_id == batch_id)
        .order_by(Product.created_at, Product.id)
    ).all()
    products[1].approval_status = "SUSPENDED"
    products[2].approval_status = "RECALLED"
    db_session.commit()

    response = client.post(
        f"/api/v1/admin/product-registration-batches/{batch_id}/approve",
        headers=headers,
    )

    assert response.status_code == 200, response.text
    assert response.json()["products"][0]["approval_status"] == "APPROVED"
    assert response.json()["products"][1]["approval_status"] == "SUSPENDED"
    assert response.json()["products"][2]["approval_status"] == "RECALLED"
    assert "Suspended and recalled products were left unchanged." in response.json()["approval_message"]


def test_batch_selected_approval_rejection_and_status_derivation(
    client, db_session, product_sequences
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    created = create_batch_request(client, headers, category_id, manufacturer_id, 2)
    assert created.status_code == 201, created.text
    batch_id = UUID(created.json()["id"])
    base_url = f"/api/v1/admin/product-registration-batches/{batch_id}"
    submitted = client.post(f"{base_url}/submit", headers=headers)
    assert submitted.status_code == 200, submitted.text
    product_ids = [product["id"] for product in submitted.json()["products"]]

    selected = client.post(
        f"{base_url}/approve-selected",
        headers=headers,
        json={"product_ids": [product_ids[0]]},
    )
    assert selected.status_code == 200, selected.text
    assert selected.json()["status"] == "PARTIALLY_APPROVED"
    assert [product["approval_status"] for product in selected.json()["products"]] == [
        "APPROVED",
        "PENDING_REVIEW",
    ]

    missing_reason = client.post(
        f"{base_url}/reject",
        headers=headers,
        json={"reason": "  "},
    )
    assert missing_reason.status_code == 422

    rejected = client.post(
        f"{base_url}/reject",
        headers=headers,
        json={"reason": "Required certification was not supplied"},
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["status"] == "PARTIALLY_APPROVED"
    assert [product["approval_status"] for product in rejected.json()["products"]] == [
        "APPROVED",
        "REJECTED",
    ]
    rejection = db_session.scalar(
        select(ProductApprovalHistory).where(
            ProductApprovalHistory.product_id == UUID(product_ids[1]),
            ProductApprovalHistory.action == "REJECT",
        )
    )
    assert rejection is not None
    assert rejection.note == "Required certification was not supplied"
    batch_rejection_audit = db_session.scalar(
        select(AuditLog).where(
            AuditLog.event_type == "product.registration_batch_rejected",
            AuditLog.resource_id == str(batch_id),
        )
    )
    assert batch_rejection_audit.event_metadata["reason"] == (
        "Required certification was not supplied"
    )


def test_reprinting_batch_uses_saved_qr_records_without_creating_products(
    client, db_session, product_sequences
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    created = create_batch_request(client, headers, category_id, manufacturer_id, 1)
    assert created.status_code == 201, created.text
    batch_id = UUID(created.json()["id"])
    product = db_session.scalar(select(Product).where(Product.registration_batch_id == batch_id))
    qr = db_session.scalar(select(ProductQrCode).where(ProductQrCode.product_id == product.id))
    product_count = db_session.scalar(select(func.count()).select_from(Product))

    path = f"/api/v1/admin/product-registration-batches/{batch_id}/qr-labels.pdf"
    unapproved_response = client.get(
        path, headers=headers, params={"product_ids": str(product.id)}
    )
    assert unapproved_response.status_code == 409
    assert "not approved" in unapproved_response.json()["detail"]
    failed_event = db_session.scalar(
        select(AuditLog).where(
            AuditLog.event_type
            == "product.registration_batch_qr_pdf_generation_failed",
            AuditLog.resource_id == str(batch_id),
        )
    )
    assert failed_event.event_metadata["operation_status"] == "FAILED"

    submitted = client.post(
        f"/api/v1/admin/product-registration-batches/{batch_id}/submit",
        headers=headers,
    )
    assert submitted.status_code == 200, submitted.text
    approved = client.post(
        f"/api/v1/admin/product-registration-batches/{batch_id}/approve",
        headers=headers,
    )
    assert approved.status_code == 200, approved.text

    for _ in range(2):
        response = client.get(path, headers=headers, params={"product_ids": str(product.id)})
        assert response.status_code == 200, response.text
        assert len(re.findall(rb"/Type\s*/Page\b", response.content)) == 1
        assert b"NOT APPROVED" not in response.content
        assert b"Batch product 1" in response.content
        assert b"HP-PRD-" not in response.content

    db_session.expire_all()
    assert db_session.scalar(select(func.count()).select_from(Product)) == product_count
    saved_qr = db_session.scalar(select(ProductQrCode).where(ProductQrCode.product_id == product.id))
    assert saved_qr.id == qr.id
    assert saved_qr.token_hash == qr.token_hash
    assert db_session.scalar(
        select(func.count()).select_from(AuditLog).where(
            AuditLog.event_type == "product.registration_batch_qr_pdf_generated",
            AuditLog.resource_id == str(batch_id),
        )
    ) == 2
    succeeded_event = db_session.scalar(
        select(AuditLog)
        .where(
            AuditLog.event_type == "product.registration_batch_qr_pdf_generated",
            AuditLog.resource_id == str(batch_id),
        )
        .order_by(AuditLog.created_at.desc())
    )
    assert succeeded_event.event_metadata["operation_status"] == "SUCCEEDED"
    assert succeeded_event.event_metadata["label_count"] == 1
    assert succeeded_event.event_metadata["page_count"] == 1
    assert succeeded_event.event_metadata["product_ids"] == [str(product.id)]

    detail = client.get(
        f"/api/v1/admin/product-registration-batches/{batch_id}",
        headers=headers,
    )
    assert detail.status_code == 200, detail.text
    assert detail.json()["products"][0]["previously_printed"]


@pytest.mark.parametrize(
    ("corruption", "expected_issue"),
    [
        ("missing_qr", "stored QR identity is missing"),
        ("missing_qr_image", "stored QR image is missing or invalid"),
        ("missing_serial", "serial number is missing"),
    ],
)
def test_batch_qr_pdf_rejects_missing_persistent_identity(
    client, db_session, test_settings, product_sequences, corruption, expected_issue
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    created = create_batch_request(client, headers, category_id, manufacturer_id, 1)
    assert created.status_code == 201, created.text
    batch_id = UUID(created.json()["id"])
    product = db_session.scalar(
        select(Product).where(Product.registration_batch_id == batch_id)
    )
    product_id = product.id

    submitted = client.post(
        f"/api/v1/admin/product-registration-batches/{batch_id}/submit",
        headers=headers,
    )
    assert submitted.status_code == 200, submitted.text
    approved = client.post(
        f"/api/v1/admin/product-registration-batches/{batch_id}/approve",
        headers=headers,
    )
    assert approved.status_code == 200, approved.text

    if corruption == "missing_qr":
        qr = db_session.scalar(
            select(ProductQrCode).where(ProductQrCode.product_id == product_id)
        )
        db_session.delete(qr)
    elif corruption == "missing_qr_image":
        qr = db_session.scalar(
            select(ProductQrCode).where(ProductQrCode.product_id == product_id)
        )
        (test_settings.media_storage_dir / qr.image_path).unlink()
    else:
        product.serial_number = ""
    db_session.commit()

    detail = client.get(
        f"/api/v1/admin/product-registration-batches/{batch_id}",
        headers=headers,
    )
    assert detail.status_code == 200, detail.text
    product_detail = detail.json()["products"][0]
    assert not product_detail["printable"]
    assert any(expected_issue in issue for issue in product_detail["printability_issues"])

    response = client.get(
        f"/api/v1/admin/product-registration-batches/{batch_id}/qr-labels.pdf",
        headers=headers,
        params={"product_ids": str(product_id)},
    )
    assert response.status_code == 409
    assert expected_issue in response.json()["detail"]
    assert db_session.scalar(
        select(func.count()).select_from(AuditLog).where(
            AuditLog.event_type == "product.registration_batch_qr_pdf_generated",
            AuditLog.resource_id == str(batch_id),
        )
    ) == 0


def test_batch_qr_pdf_rejects_empty_and_out_of_batch_selections(
    client, db_session, product_sequences
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    created = create_batch_request(client, headers, category_id, manufacturer_id, 1)
    assert created.status_code == 201, created.text
    batch_id = UUID(created.json()["id"])
    path = f"/api/v1/admin/product-registration-batches/{batch_id}/qr-labels.pdf"

    empty_selection = client.get(
        path,
        headers=headers,
        params=[("product_ids", "")],
    )
    out_of_batch = client.get(
        path,
        headers=headers,
        params={"product_ids": str(uuid4())},
    )

    assert empty_selection.status_code == 422
    assert out_of_batch.status_code == 409
    assert "does not exist in this batch" in out_of_batch.json()["detail"]


def test_registration_batch_routes_require_government_admin(
    client, db_session, test_settings
):
    assert client.get("/api/v1/admin/product-registration-batches").status_code == 401
    customer_role = Role(name="CUSTOMER", scope="CUSTOMER")
    customer = User(
        username=f"batch-customer-{uuid4().hex[:8]}",
        password_hash=hash_password(ADMIN_PASSWORD),
        roles=[customer_role],
    )
    db_session.add(customer)
    db_session.flush()
    auth_session = AuthSession(
        user_id=customer.id,
        expires_at=datetime.now(UTC) + timedelta(days=1),
    )
    db_session.add(auth_session)
    db_session.commit()
    token, _ = create_access_token(customer.id, auth_session.id, test_settings)

    response = client.get(
        "/api/v1/admin/product-registration-batches",
        headers={"Authorization": f"Bearer {token}"},
    )
    approval_response = client.post(
        f"/api/v1/admin/product-registration-batches/{uuid4()}/approve",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 403
    assert approval_response.status_code == 403
