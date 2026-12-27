import json
from io import BytesIO
from uuid import UUID, uuid4

import pytest
from PIL import Image
from sqlalchemy import select

from app.models import (
    Importer,
    Product,
    ProductBatch,
    ProductPrice,
    ProductQrCode,
    ProductSerial,
    RegistrationBatch,
    RegistrationBatchSample,
    Role,
    User,
)
from app.qr_codes import hash_verification_token
from app.security import hash_password

ADMIN_PASSWORD = "Strong-government-password-41"


def create_admin(client, db_session):
    role = db_session.scalar(select(Role).where(Role.name == "ADMIN_GOVERNMENT"))
    if role is None:
        role = Role(name="ADMIN_GOVERNMENT", is_super_admin=True)
        db_session.add(role)
    username = f"batch-gen-admin-{uuid4().hex[:12]}"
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


def create_catalog_records(client, headers):
    category = client.post(
        "/api/v1/admin/products/categories",
        headers=headers,
        json={"name": f"Generated category {uuid4().hex[:8]}"},
    )
    manufacturer = client.post(
        "/api/v1/admin/products/manufacturers",
        headers=headers,
        json={"name": f"Generated manufacturer {uuid4().hex[:8]}"},
    )
    assert category.status_code == 201
    assert manufacturer.status_code == 201
    return category.json()["id"], manufacturer.json()["id"]


def image_bytes():
    image = BytesIO()
    Image.new("RGB", (8, 8), color="white").save(image, format="PNG")
    return image.getvalue()


def create_sample_batch(
    client,
    headers,
    category_id,
    manufacturer_id,
    batch_number=None,
    total_quantity=1,
):
    batch_number = batch_number or f"GEN-{uuid4().hex[:10]}"
    importer_response = client.post(
        "/api/v1/admin/products/importers",
        headers=headers,
        json={"name": f"Generation importer {uuid4().hex[:8]}", "country": "Somalia"},
    )
    assert importer_response.status_code == 201
    batch_json = {
        "batch_number": batch_number,
        "name": "Generation test",
        "importer_name": importer_response.json()["name"],
        "category_id": category_id,
        "manufacturer_id": manufacturer_id,
        "registration_date": "2026-12-01",
        "total_quantity": total_quantity,
        "notes": "Master sample generation",
    }
    sample_json = {
        "name": "Sample rice",
        "brand": "Hubiye",
        "country_of_origin": "Somalia",
        "importer_id": importer_response.json()["id"],
        "description": "Approved master sample description",
        "manufacturing_date": "2026-10-01",
        "expiry_date": "2027-10-01",
        "product_quality": "standard",
        "quality_information": "Grade A",
        "max_allowed_selling_price": "18.25",
        "currency": "SOS",
        "allowed_restrictions": "Adults only",
        "product_references": "QA-REF-100",
    }
    response = client.post(
        "/api/v1/admin/product-registration-batches/sample",
        headers=headers,
        data={
            "batch_json": json.dumps(batch_json),
            "master_sample_json": json.dumps(sample_json),
        },
        files={"sample_image": ("sample.png", image_bytes(), "image/png")},
    )
    return response, sample_json


@pytest.fixture
def generation_sequences(monkeypatch):
    values = {"product_code_seq": 0, "product_serial_seq": 0}

    def next_value(_db_session, sequence_name):
        values[sequence_name] += 1
        return values[sequence_name]

    monkeypatch.setattr(
        "app.api.v1.registration_batches.next_product_sequence_value", next_value
    )
    return values


@pytest.mark.parametrize("quantity", [1, 10, 100, 1000])
def test_master_sample_generates_independent_inheriting_products(
    client,
    db_session,
    test_settings,
    generation_sequences,
    quantity,
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    draft_response, sample_values = create_sample_batch(
        client, headers, category_id, manufacturer_id, total_quantity=quantity
    )

    assert draft_response.status_code == 201, draft_response.text
    draft = draft_response.json()
    assert draft["status"] == "DRAFT"
    assert draft["total_quantity"] == quantity
    assert draft["generated_products"] == 0
    assert draft["master_sample"]["name"] == sample_values["name"]
    sample_image = client.get(
        draft["master_sample"]["image_url"],
        headers=headers,
    )
    assert sample_image.status_code == 200
    assert sample_image.headers["content-type"] == "image/png"
    batch_id = UUID(draft["id"])
    sample_id = UUID(draft["master_sample"]["id"])

    updated_sample = {
        key: value
        for key, value in sample_values.items()
        if key not in {"quality_information", "allowed_restrictions", "product_references"}
    }
    updated_sample["description"] = "Updated without submitting legacy sample fields"
    update_response = client.patch(
        f"/api/v1/admin/product-registration-batches/{batch_id}/sample",
        headers=headers,
        data={"master_sample_json": json.dumps(updated_sample)},
    )
    assert update_response.status_code == 200, update_response.text
    assert update_response.json()["master_sample"]["quality_information"] == "Grade A"
    assert update_response.json()["master_sample"]["allowed_restrictions"] == "Adults only"
    assert update_response.json()["master_sample"]["product_references"] == "QA-REF-100"

    generated = client.post(
        f"/api/v1/admin/product-registration-batches/{batch_id}/generate",
        headers=headers,
        json={"quantity": quantity},
    )
    assert generated.status_code == 200, generated.text
    result = generated.json()
    products = result["products"]
    assert result["total_quantity"] == quantity
    assert result["generated_products"] == quantity
    assert result["draft_products"] == quantity
    assert result["pending_products"] == 0
    assert result["status"] == "DRAFT"
    assert len(products) == quantity
    assert len({product["id"] for product in products}) == quantity
    assert len({product["product_code"] for product in products}) == quantity
    assert len({product["serial_number"] for product in products}) == quantity
    assert all(product["qr_generated"] for product in products)
    assert all(product["name"] == sample_values["name"] for product in products)
    assert all(product["brand"] == sample_values["brand"] for product in products)
    assert all(product["country_of_origin"] == sample_values["country_of_origin"] for product in products)
    assert all(product["quality_information"] == "Grade A" for product in products)
    assert all(product["allowed_restrictions"] == sample_values["allowed_restrictions"] for product in products)
    assert all(product["product_references"] == sample_values["product_references"] for product in products)
    assert all(product["manufacturing_date"] == sample_values["manufacturing_date"] for product in products)
    assert all(product["expiry_date"] == sample_values["expiry_date"] for product in products)
    assert all(product["max_allowed_selling_price"] == "18.25" for product in products)
    sample = db_session.get(RegistrationBatchSample, sample_id)
    assert sample is not None
    rows = db_session.scalars(
        select(Product).where(Product.registration_batch_id == batch_id)
    ).all()
    assert len(rows) == quantity
    assert {product.image_path for product in rows} == {sample.image_path}
    assert {product.source_sample_id for product in rows} == {sample_id}
    qr_records = [
        db_session.scalar(select(ProductQrCode).where(ProductQrCode.product_id == product.id))
        for product in rows
    ]
    assert len({qr.token_hash for qr in qr_records}) == quantity
    assert len({qr.image_path for qr in qr_records}) == quantity
    serial_rows = db_session.scalars(select(ProductSerial)).all()
    generated_serials = {
        serial.serial_number for serial in serial_rows if serial.serial_number.startswith("HP-")
    }
    assert len(generated_serials) >= quantity
    assert len(
        {
            db_session.scalar(
                select(ProductBatch.id).where(
                    ProductBatch.product_id == product.id,
                    ProductBatch.batch_code == result["batch_number"],
                )
            )
            for product in rows
        }
    ) == quantity
    assert all(
        db_session.scalar(select(ProductPrice.id).where(ProductPrice.product_id == p.id))
        is not None
        for p in rows
    )

    post_generation_edit = client.patch(
        f"/api/v1/admin/product-registration-batches/{batch_id}/sample",
        headers=headers,
        data={"master_sample_json": json.dumps(sample_values)},
    )
    assert post_generation_edit.status_code == 409


def test_batch_generation_rejects_invalid_quantity_missing_image_and_duplicate_number(
    client, db_session, test_settings, generation_sequences
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    draft, _ = create_sample_batch(
        client, headers, category_id, manufacturer_id, "GEN-DUPLICATE", total_quantity=2
    )
    batch_id = draft.json()["id"]

    limits = client.get(
        "/api/v1/admin/product-registration-batches/generation-limits",
        headers=headers,
    )
    assert limits.status_code == 200
    assert limits.json()["max_quantity"] == 1000
    zero_quantity = client.post(
        f"/api/v1/admin/product-registration-batches/{batch_id}/generate",
        headers=headers,
        json={"quantity": 0},
    )
    assert zero_quantity.status_code == 422
    test_settings.max_batch_generation_quantity = 3
    assert client.get(
        "/api/v1/admin/product-registration-batches/generation-limits",
        headers=headers,
    ).json()["max_quantity"] == 3
    over_configured_limit = client.post(
        f"/api/v1/admin/product-registration-batches/{batch_id}/generate",
        headers=headers,
        json={"quantity": 3},
    )
    assert over_configured_limit.status_code == 422
    within_configured_limit = client.post(
        f"/api/v1/admin/product-registration-batches/{batch_id}/generate",
        headers=headers,
        json={"quantity": 2},
    )
    assert within_configured_limit.status_code == 200

    duplicate, _ = create_sample_batch(
        client, headers, category_id, manufacturer_id, "gen-duplicate"
    )
    assert duplicate.status_code == 409

    batch_payload = {
        "batch_number": "GEN-NO-IMAGE",
        "importer_name": draft.json()["importer_name"],
        "category_id": category_id,
        "manufacturer_id": manufacturer_id,
        "registration_date": "2026-12-01",
    }
    sample_payload = {
        "name": "Image missing",
        "brand": "Hubiye",
        "country_of_origin": "Somalia",
        "importer_id": draft.json()["master_sample"]["importer_id"],
        "product_quality": "standard",
    }
    missing_image = client.post(
        "/api/v1/admin/product-registration-batches/sample",
        headers=headers,
        data={
            "batch_json": json.dumps(batch_payload),
            "master_sample_json": json.dumps(sample_payload),
        },
    )
    assert missing_image.status_code == 422


def test_master_sample_importer_quality_and_generation_count_are_independent(
    client, db_session, generation_sequences
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    draft, sample_values = create_sample_batch(
        client, headers, category_id, manufacturer_id
    )
    batch_id = draft.json()["id"]
    importer_id = sample_values["importer_id"]
    importer = db_session.get(Importer, UUID(importer_id))
    assert importer is not None
    assert draft.json()["master_sample"]["importer_name"] == importer.name
    assert draft.json()["total_quantity"] == 1
    sample_update = client.patch(
        f"/api/v1/admin/product-registration-batches/{batch_id}/sample",
        headers=headers,
        data={
            "master_sample_json": json.dumps(
                {
                    **sample_values,
                    "importer_id": importer_id,
                    "product_quality": "high",
                }
            )
        },
    )
    assert sample_update.status_code == 200, sample_update.text
    sample_response = sample_update.json()["master_sample"]
    assert sample_response["importer_id"] == importer_id
    assert sample_response["importer_name"] == importer.name
    assert sample_response["product_quality"] == "high"
    assert sample_update.json()["importer_name"] == importer.name

    generated = client.post(
        f"/api/v1/admin/product-registration-batches/{batch_id}/generate",
        headers=headers,
        json={"quantity": 1},
    )
    assert generated.status_code == 200, generated.text
    assert generated.json()["total_quantity"] == 1
    assert generated.json()["generated_products"] == 1
    assert len(generated.json()["products"]) == 1
    duplicate_generation = client.post(
        f"/api/v1/admin/product-registration-batches/{batch_id}/generate",
        headers=headers,
        json={"quantity": 2},
    )
    assert duplicate_generation.status_code == 409
    assert all(product["product_quality"] == "high" for product in generated.json()["products"])
    assert {
        product.importer_id
        for product in db_session.scalars(
            select(Product).where(
                Product.registration_batch_id == UUID(batch_id)
            )
        )
    } == {UUID(importer_id)}
    assert all(
        product.product_quality == "high"
        for product in db_session.scalars(
            select(Product).where(
                Product.registration_batch_id == UUID(batch_id)
            )
        )
    )


def test_batch_quantity_validation_and_update(client, db_session, test_settings):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    draft, _ = create_sample_batch(client, headers, category_id, manufacturer_id)
    batch_id = draft.json()["id"]

    zero_quantity = client.patch(
        f"/api/v1/admin/product-registration-batches/{batch_id}",
        headers=headers,
        json={"total_quantity": 0},
    )
    assert zero_quantity.status_code == 422

    test_settings.max_batch_generation_quantity = 3
    excessive_quantity = client.patch(
        f"/api/v1/admin/product-registration-batches/{batch_id}",
        headers=headers,
        json={"total_quantity": 4},
    )
    assert excessive_quantity.status_code == 422

    updated = client.patch(
        f"/api/v1/admin/product-registration-batches/{batch_id}",
        headers=headers,
        json={"total_quantity": 2},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["total_quantity"] == 2

    beyond_total = client.post(
        f"/api/v1/admin/product-registration-batches/{batch_id}/generate",
        headers=headers,
        json={"quantity": 3},
    )
    assert beyond_total.status_code == 422
    assert beyond_total.json()["detail"] == "Generation Count cannot exceed Batch Total Quantity"


def test_batch_response_uses_existing_sample_importer_relationship(
    client, db_session
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    draft, sample_values = create_sample_batch(
        client, headers, category_id, manufacturer_id
    )
    batch_id = UUID(draft.json()["id"])
    importer = db_session.get(Importer, UUID(sample_values["importer_id"]))
    batch = db_session.get(RegistrationBatch, batch_id)
    assert importer is not None and batch is not None

    batch.importer_name = "Old importer snapshot"
    db_session.commit()
    detail = client.get(
        f"/api/v1/admin/product-registration-batches/{batch_id}",
        headers=headers,
    )
    listed = client.get(
        "/api/v1/admin/product-registration-batches",
        headers=headers,
    )

    assert detail.status_code == 200, detail.text
    assert detail.json()["importer_name"] == importer.name
    assert detail.json()["master_sample"]["importer_id"] == str(importer.id)
    assert listed.status_code == 200, listed.text
    assert next(item for item in listed.json() if item["id"] == str(batch_id))["importer_name"] == importer.name



def test_saved_sample_and_batch_update_commit_together(client, db_session):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    draft, sample_values = create_sample_batch(
        client, headers, category_id, manufacturer_id
    )
    batch_id = draft.json()["id"]
    importer = db_session.get(Importer, UUID(sample_values["importer_id"]))
    assert importer is not None
    batch_update = {
        "name": "Atomic update",
        "importer_name": importer.name,
        "category_id": category_id,
        "manufacturer_id": manufacturer_id,
        "registration_date": "2026-12-01",
        "total_quantity": 3,
    }

    failed_update = client.patch(
        f"/api/v1/admin/product-registration-batches/{batch_id}/sample",
        headers=headers,
        data={
            "batch_json": json.dumps(batch_update),
            "master_sample_json": json.dumps(
                {**sample_values, "importer_id": str(uuid4())}
            ),
        },
    )
    assert failed_update.status_code == 422
    db_session.expire_all()
    persisted_batch = db_session.get(RegistrationBatch, UUID(batch_id))
    persisted_sample = db_session.scalar(
        select(RegistrationBatchSample).where(
            RegistrationBatchSample.registration_batch_id == UUID(batch_id)
        )
    )
    assert persisted_batch is not None
    assert persisted_batch.total_quantity == 1
    assert persisted_batch.name == "Generation test"
    assert persisted_sample is not None
    assert persisted_sample.importer_id == UUID(sample_values["importer_id"])

    updated_sample_values = {
        **sample_values,
        "description": "Saved in the same transaction as the batch",
    }
    successful_update = client.patch(
        f"/api/v1/admin/product-registration-batches/{batch_id}/sample",
        headers=headers,
        data={
            "batch_json": json.dumps(batch_update),
            "master_sample_json": json.dumps(updated_sample_values),
        },
    )
    assert successful_update.status_code == 200, successful_update.text
    result = successful_update.json()
    assert result["total_quantity"] == 3
    assert result["name"] == "Atomic update"
    assert result["master_sample"]["description"] == updated_sample_values["description"]


def test_master_sample_rejects_invalid_or_inactive_importer(
    client, db_session
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    draft, sample_values = create_sample_batch(
        client, headers, category_id, manufacturer_id
    )
    invalid_importer = client.patch(
        f"/api/v1/admin/product-registration-batches/{draft.json()['id']}/sample",
        headers=headers,
        data={
            "master_sample_json": json.dumps(
                {**sample_values, "importer_id": str(uuid4())}
            )
        },
    )
    assert invalid_importer.status_code == 422
    invalid_quality = client.patch(
        f"/api/v1/admin/product-registration-batches/{draft.json()['id']}/sample",
        headers=headers,
        data={
            "master_sample_json": json.dumps(
                {**sample_values, "product_quality": "unlisted"}
            )
        },
    )
    assert invalid_quality.status_code == 422

    importer_response = client.post(
        "/api/v1/admin/products/importers",
        headers=headers,
        json={"name": f"Inactive sample importer {uuid4().hex[:8]}"},
    )
    assert importer_response.status_code == 201
    importer_id = importer_response.json()["id"]
    importer = db_session.get(Importer, UUID(importer_id))
    assert importer is not None
    importer.is_active = False
    db_session.commit()
    inactive_importer = client.patch(
        f"/api/v1/admin/product-registration-batches/{draft.json()['id']}/sample",
        headers=headers,
        data={
            "master_sample_json": json.dumps(
                {**sample_values, "importer_id": importer_id}
            )
        },
    )
    assert inactive_importer.status_code == 422


def test_sample_create_requires_importer_and_accepts_legacy_total_quantity(
    client, db_session
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    draft, sample_values = create_sample_batch(
        client, headers, category_id, manufacturer_id
    )
    importer_name = draft.json()["importer_name"]
    assert draft.json()["total_quantity"] == 1
    assert "total_quantity" not in sample_values

    legacy_quantity = client.post(
        "/api/v1/admin/product-registration-batches/sample",
        headers=headers,
        data={
            "batch_json": json.dumps(
                {
                    "batch_number": f"GEN-LEGACY-QUANTITY-{uuid4().hex[:8]}",
                    "importer_name": importer_name,
                    "category_id": category_id,
                    "manufacturer_id": manufacturer_id,
                    "registration_date": "2026-12-01",
                    "total_quantity": 1,
                }
            ),
            "master_sample_json": json.dumps(sample_values),
        },
        files={"sample_image": ("sample.png", image_bytes(), "image/png")},
    )
    assert legacy_quantity.status_code == 201, legacy_quantity.text
    assert legacy_quantity.json()["total_quantity"] == 1

    for selected_importer in (None, str(uuid4())):
        sample_payload = dict(sample_values)
        if selected_importer is None:
            sample_payload.pop("importer_id")
        else:
            sample_payload["importer_id"] = selected_importer
        response = client.post(
            "/api/v1/admin/product-registration-batches/sample",
            headers=headers,
            data={
                "batch_json": json.dumps(
                    {
                        "batch_number": f"GEN-IMPORTER-VALIDATION-{uuid4().hex[:8]}",
                        "importer_name": importer_name,
                        "category_id": category_id,
                        "manufacturer_id": manufacturer_id,
                        "registration_date": "2026-12-01",
                    }
                ),
                "master_sample_json": json.dumps(sample_payload),
            },
            files={"sample_image": ("sample.png", image_bytes(), "image/png")},
        )
        assert response.status_code == 422
        if selected_importer is None:
            assert response.json()["detail"] == "Choose a registered importer"
        else:
            assert response.json()["detail"] == "Choose an active importer"

    mismatched_name = client.post(
        "/api/v1/admin/product-registration-batches/sample",
        headers=headers,
        data={
            "batch_json": json.dumps(
                {
                    "batch_number": f"GEN-IMPORTER-MISMATCH-{uuid4().hex[:8]}",
                    "importer_name": "Unregistered importer name",
                    "category_id": category_id,
                    "manufacturer_id": manufacturer_id,
                    "registration_date": "2026-12-01",
                }
            ),
            "master_sample_json": json.dumps(sample_values),
        },
        files={"sample_image": ("sample.png", image_bytes(), "image/png")},
    )
    assert mismatched_name.status_code == 422

    missing_quality = dict(sample_values)
    missing_quality.pop("product_quality")
    response = client.post(
        "/api/v1/admin/product-registration-batches/sample",
        headers=headers,
        data={
            "batch_json": json.dumps(
                {
                    "batch_number": f"GEN-QUALITY-REQUIRED-{uuid4().hex[:8]}",
                    "importer_name": importer_name,
                    "category_id": category_id,
                    "manufacturer_id": manufacturer_id,
                    "registration_date": "2026-12-01",
                }
            ),
            "master_sample_json": json.dumps(missing_quality),
        },
        files={"sample_image": ("sample.png", image_bytes(), "image/png")},
    )
    assert response.status_code == 422

    missing_importer_name = client.post(
        "/api/v1/admin/product-registration-batches/sample",
        headers=headers,
        data={
            "batch_json": json.dumps(
                {
                    "batch_number": f"GEN-IMPORTER-NAME-MISSING-{uuid4().hex[:8]}",
                    "category_id": category_id,
                    "manufacturer_id": manufacturer_id,
                    "registration_date": "2026-12-01",
                }
            ),
            "master_sample_json": json.dumps(sample_values),
        },
        files={"sample_image": ("sample.png", image_bytes(), "image/png")},
    )
    assert missing_importer_name.status_code == 201, missing_importer_name.text
    assert missing_importer_name.json()["importer_name"] == importer_name

    misplaced_quantity = client.post(
        "/api/v1/admin/product-registration-batches/sample",
        headers=headers,
        data={
            "batch_json": json.dumps(
                {
                    "batch_number": f"GEN-QUANTITY-MISPLACED-{uuid4().hex[:8]}",
                    "importer_name": importer_name,
                    "category_id": category_id,
                    "manufacturer_id": manufacturer_id,
                    "registration_date": "2026-12-01",
                }
            ),
            "master_sample_json": json.dumps(
                {**sample_values, "total_quantity": 1}
            ),
        },
        files={"sample_image": ("sample.png", image_bytes(), "image/png")},
    )
    assert misplaced_quantity.status_code == 422
    assert "total_quantity" in misplaced_quantity.text


def test_batch_generation_rolls_back_all_products_on_qr_failure(
    client,
    db_session,
    generation_sequences,
    monkeypatch,
    test_settings,
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    draft, _ = create_sample_batch(
        client, headers, category_id, manufacturer_id, total_quantity=3
    )
    batch_id = UUID(draft.json()["id"])
    real_save_qr = __import__(
        "app.api.v1.registration_batches", fromlist=["save_qr_image"]
    ).save_qr_image
    generated_paths = []

    def fail_on_second_qr(token, product_id, settings):
        if generated_paths:
            raise RuntimeError("Injected QR writer failure")
        path = real_save_qr(token, product_id, settings)
        generated_paths.append(path)
        return path

    monkeypatch.setattr(
        "app.api.v1.registration_batches.save_qr_image", fail_on_second_qr
    )
    with pytest.raises(RuntimeError, match="Injected QR writer failure"):
        client.post(
            f"/api/v1/admin/product-registration-batches/{batch_id}/generate",
            headers=headers,
            json={"quantity": 3},
        )

    batch = db_session.get(RegistrationBatch, batch_id)
    assert batch is not None
    assert batch.status == "DRAFT"
    assert batch.total_quantity == 3
    assert db_session.scalar(
        select(Product.id).where(Product.registration_batch_id == batch_id)
    ) is None
    assert len(generated_paths) == 1
    image_path = test_settings.media_storage_dir / generated_paths[0]
    assert not image_path.exists()


def test_batch_sample_and_generation_require_government_admin(client):
    response = client.post(
        "/api/v1/admin/product-registration-batches/sample",
        data={"batch_json": "{}", "master_sample_json": "{}"},
        files={"sample_image": ("sample.png", image_bytes(), "image/png")},
    )
    assert response.status_code == 401


def test_generated_qr_and_serial_resolve_to_their_own_products(
    client, db_session, generation_sequences, monkeypatch
):
    headers = create_admin(client, db_session)
    category_id, manufacturer_id = create_catalog_records(client, headers)
    tokens = iter(("master-sample-product-1", "master-sample-product-2"))
    monkeypatch.setattr(
        "app.api.v1.registration_batches.create_verification_token",
        lambda: next(tokens),
    )
    draft, _ = create_sample_batch(
        client, headers, category_id, manufacturer_id, total_quantity=2
    )
    batch_id = draft.json()["id"]
    generated = client.post(
        f"/api/v1/admin/product-registration-batches/{batch_id}/generate",
        headers=headers,
        json={"quantity": 2},
    )
    assert generated.status_code == 200, generated.text

    products_by_serial = {
        product["serial_number"]: product for product in generated.json()["products"]
    }
    for token in ("master-sample-product-1", "master-sample-product-2"):
        serial = db_session.scalar(
            select(ProductSerial).where(
                ProductSerial.qr_token_hash == hash_verification_token(token),
            )
        )
        assert serial is not None
        product = products_by_serial[serial.serial_number]
        assert client.post(
            f"/api/v1/admin/products/{product['id']}/approval",
            headers=headers,
            json={"action": "SUBMIT"},
        ).status_code == 200
        assert client.post(
            f"/api/v1/admin/products/{product['id']}/approval",
            headers=headers,
            json={"action": "APPROVE"},
        ).status_code == 200

        verified = client.post(
            "/api/v1/public/verify",
            json={"token": token, "request_id": str(uuid4())},
        )
        assert verified.status_code == 200, verified.text
        assert verified.json()["product"]["id"] == product["id"]
        serial_result = client.get(
            f"/api/v1/public/verify/serial/{product['serial_number']}"
        )
        assert serial_result.status_code == 200, serial_result.text
        assert serial_result.json()["product"]["id"] == product["id"]
