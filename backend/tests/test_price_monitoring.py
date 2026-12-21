from datetime import UTC, date, datetime, timedelta
from io import BytesIO
from uuid import UUID, uuid4

from PIL import Image
from sqlalchemy import func, select

from app.models import (
    AuditLog,
    AuthSession,
    City,
    CustomerPriceReport,
    CustomerPriceReportHistory,
    CustomerProfile,
    Manufacturer,
    Permission,
    Product,
    ProductCategory,
    ProductPrice,
    Region,
    Role,
    User,
)
from app.security import create_access_token, hash_password


def add_user(db_session, test_settings, *, role_name: str) -> tuple[User, dict[str, str]]:
    role = db_session.scalar(select(Role).where(Role.name == role_name))
    if role is None:
        role = Role(
            name=role_name,
            scope="CUSTOMER" if role_name == "CUSTOMER" else "GOVERNMENT",
            is_super_admin=role_name == "ADMIN_GOVERNMENT",
        )
        db_session.add(role)
        db_session.flush()
    user = User(
        username=f"{role_name.lower()}-{uuid4().hex[:8]}",
        password_hash=hash_password("Strong-test-password-41"),
        roles=[role],
    )
    if role_name == "CUSTOMER":
        user.customer_profile = CustomerProfile(
            phone_number=f"+25261{uuid4().int % 10**7:07d}",
            phone_verified_at=datetime.now(UTC),
        )
    db_session.add(user)
    db_session.commit()
    auth_session = AuthSession(
        user_id=user.id,
        expires_at=datetime.now(UTC) + timedelta(days=1),
    )
    db_session.add(auth_session)
    db_session.commit()
    token, _ = create_access_token(user.id, auth_session.id, test_settings)
    return user, {"Authorization": f"Bearer {token}"}


def add_product_and_location(
    db_session,
    admin: User,
    *,
    name: str = "Price monitoring product",
):
    category = ProductCategory(name=f"Category-{uuid4().hex[:8]}")
    manufacturer = Manufacturer(name=f"Manufacturer-{uuid4().hex[:8]}")
    region = Region(name=f"Region-{uuid4().hex[:8]}")
    city = City(region=region, name=f"City-{uuid4().hex[:8]}")
    db_session.add_all([category, manufacturer, city])
    db_session.flush()
    product = Product(
        product_code=f"PRICE-{uuid4().hex[:10]}",
        serial_number=f"HP-{uuid4().hex[:10]}",
        name=name,
        brand="Price test",
        category_id=category.id,
        manufacturer_id=manufacturer.id,
        country_of_origin="Somalia",
        created_by_user_id=admin.id,
        approval_status="APPROVED",
    )
    db_session.add(product)
    db_session.commit()
    return product, city


def test_officer_directory_uses_active_government_role_scope(
    client,
    db_session,
    test_settings,
) -> None:
    role_name = f"Custom Officer {uuid4().hex[:8]}"
    officer, headers = add_user(db_session, test_settings, role_name=role_name)
    officer.roles[0].permissions.append(
        Permission(
            key="reports.view",
            module="reports",
            action="view",
            label="View reports",
        )
    )
    db_session.commit()

    response = client.get("/api/v1/admin/officers", headers=headers)

    assert response.status_code == 200
    assert response.json() == [{"id": str(officer.id), "username": officer.username}]


def price_payload(product_id, *, amount: str, effective_from: date, price_type="MAXIMUM_RETAIL"):
    return {
        "product_id": str(product_id),
        "price_type": price_type,
        "amount": amount,
        "currency": "SOS",
        "effective_from": effective_from.isoformat(),
    }


def make_receipt() -> bytes:
    image = Image.new("RGB", (4, 4), color="white")
    data = BytesIO()
    image.save(data, format="PNG")
    return data.getvalue()


def submit_price_report(client, headers, product_id, city_id, *, receipt: bytes | None = None):
    files = (
        {"receipt": ("receipt.png", receipt, "image/png")}
        if receipt is not None
        else None
    )
    return client.post(
        "/api/v1/customer/price-reports",
        headers=headers,
        data={
            "product_id": str(product_id),
            "city_id": str(city_id),
            "seller_name": "Test shop",
            "actual_price": "18.25",
            "currency": "SOS",
            "description": "The requested price exceeded the published maximum.",
            "report_date": date.today().isoformat(),
        },
        files=files,
    )


def test_price_changes_preserve_history_and_publish_current_price(
    client, db_session, test_settings
) -> None:
    admin, admin_headers = add_user(
        db_session, test_settings, role_name="ADMIN_GOVERNMENT"
    )
    product, _ = add_product_and_location(db_session, admin)
    today = date.today()

    first = client.post(
        "/api/v1/admin/prices",
        headers=admin_headers,
        json=price_payload(product.id, amount="12.50", effective_from=today - timedelta(days=10)),
    )
    second = client.post(
        "/api/v1/admin/prices",
        headers=admin_headers,
        json=price_payload(product.id, amount="15.00", effective_from=today),
    )
    wholesale = client.post(
        "/api/v1/admin/prices",
        headers=admin_headers,
        json=price_payload(
            product.id,
            amount="10.00",
            effective_from=today,
            price_type="WHOLESALE",
        ),
    )
    approved_selling = client.post(
        "/api/v1/admin/prices",
        headers=admin_headers,
        json=price_payload(
            product.id,
            amount="14.00",
            effective_from=today,
            price_type="APPROVED_SELLING",
        ),
    )
    public = client.get(f"/api/v1/public/products/{product.id}")
    history = client.get(
        "/api/v1/admin/prices",
        headers=admin_headers,
        params={
            "product_id": str(product.id),
            "price_type": "MAXIMUM_RETAIL",
            "page_size": 10,
        },
    )

    assert first.status_code == 201
    assert second.status_code == 201
    assert wholesale.status_code == 201
    assert approved_selling.status_code == 201
    assert public.status_code == 200
    assert public.json()["official_mrp"] == "15.00"
    assert {
        price["price_type"]: price["amount"]
        for price in public.json()["official_prices"]
    } == {
        "MAXIMUM_RETAIL": "15.00",
        "WHOLESALE": "10.00",
        "APPROVED_SELLING": "14.00",
    }
    assert history.status_code == 200
    items = history.json()["items"]
    assert len(items) == 2
    assert items[0]["category_name"]
    previous = next(item for item in items if item["id"] == first.json()["id"])
    assert previous["effective_until"].startswith(today.isoformat())
    assert previous["amount"] == "12.50"

    deactivated = client.patch(
        f"/api/v1/admin/prices/{second.json()['id']}",
        headers=admin_headers,
        json={"status": "INACTIVE"},
    )
    public_without_price = client.get(f"/api/v1/public/products/{product.id}")
    assert deactivated.status_code == 200
    assert deactivated.json()["status"] == "INACTIVE"
    assert public_without_price.json()["official_mrp"] is None
    assert {
        price["price_type"] for price in public_without_price.json()["official_prices"]
    } == {"WHOLESALE", "APPROVED_SELLING"}

    reactivated = client.patch(
        f"/api/v1/admin/prices/{second.json()['id']}",
        headers=admin_headers,
        json={"status": "ACTIVE"},
    )
    public_after_reactivation = client.get(f"/api/v1/public/products/{product.id}")
    assert reactivated.status_code == 200
    assert public_after_reactivation.json()["official_mrp"] == "15.00"


def test_customer_price_report_receipt_and_private_investigation_workflow(
    client, db_session, test_settings, tmp_path
) -> None:
    admin, admin_headers = add_user(
        db_session, test_settings, role_name="ADMIN_GOVERNMENT"
    )
    customer, customer_headers = add_user(
        db_session, test_settings, role_name="CUSTOMER"
    )
    product, city = add_product_and_location(db_session, admin)
    today = date.today()
    official = client.post(
        "/api/v1/admin/prices",
        headers=admin_headers,
        json=price_payload(product.id, amount="12.50", effective_from=today),
    )
    assert official.status_code == 201

    test_settings.media_storage_dir = tmp_path

    anonymous = submit_price_report(client, {}, product.id, city.id)
    report_response = submit_price_report(
        client, customer_headers, product.id, city.id, receipt=make_receipt()
    )
    assert anonymous.status_code == 401
    assert report_response.status_code == 201
    report_id = report_response.json()["id"]
    assert report_response.json()["status"] == "SUBMITTED"
    assert report_response.json()["official_price_snapshot"] == "12.50"
    assert report_response.json()["receipt_url"].endswith(f"{report_id}/receipt")

    customer_reports = client.get("/api/v1/customer/price-reports", headers=customer_headers)
    receipt = client.get(
        f"/api/v1/customer/price-reports/{report_id}/receipt",
        headers=customer_headers,
    )
    _, other_headers = add_user(
        db_session, test_settings, role_name="CUSTOMER"
    )
    private_receipt = client.get(
        f"/api/v1/customer/price-reports/{report_id}/receipt",
        headers=other_headers,
    )
    assert customer_reports.status_code == 200
    assert customer_reports.json()[0]["investigation_outcome"] is None
    assert receipt.status_code == 200
    assert receipt.headers["content-type"].startswith("image/")
    assert private_receipt.status_code == 404

    customer_admin_access = client.get(
        "/api/v1/admin/price-reports",
        headers=customer_headers,
    )
    assert customer_admin_access.status_code == 403
    invalid_receipt = client.post(
        "/api/v1/customer/price-reports",
        headers=customer_headers,
        data={
            "product_id": str(product.id),
            "city_id": str(city.id),
            "seller_name": "Test shop",
            "actual_price": "18.25",
            "currency": "SOS",
            "description": "The requested price exceeded the published maximum.",
            "report_date": today.isoformat(),
        },
        files={"receipt": ("receipt.png", b"not an image", "image/png")},
    )
    assert invalid_receipt.status_code == 415

    unauthorized = client.get("/api/v1/admin/price-reports")
    admin_reports = client.get("/api/v1/admin/price-reports", headers=admin_headers)
    searched_reports = client.get(
        "/api/v1/admin/price-reports",
        headers=admin_headers,
        params={"search": "Test shop"},
    )
    assert unauthorized.status_code == 401
    assert admin_reports.status_code == 200
    assert admin_reports.json()["items"][0]["reporter_phone"] == customer.customer_profile.phone_number
    assert admin_reports.json()["items"][0]["investigation_outcome"] is None
    assert searched_reports.status_code == 200
    assert searched_reports.json()["total"] == 1
    assert searched_reports.json()["items"][0]["id"] == report_id

    invalid_transition = client.patch(
        f"/api/v1/admin/price-reports/{report_id}",
        headers=admin_headers,
        json={"status": "INVESTIGATING"},
    )
    under_review = client.patch(
        f"/api/v1/admin/price-reports/{report_id}",
        headers=admin_headers,
        json={"status": "UNDER_REVIEW", "assigned_to_user_id": str(admin.id)},
    )
    investigating = client.patch(
        f"/api/v1/admin/price-reports/{report_id}",
        headers=admin_headers,
        json={"status": "INVESTIGATING", "investigation_note": "Receipt checked."},
    )
    missing_outcome = client.patch(
        f"/api/v1/admin/price-reports/{report_id}",
        headers=admin_headers,
        json={"status": "VERIFIED"},
    )
    verified = client.patch(
        f"/api/v1/admin/price-reports/{report_id}",
        headers=admin_headers,
        json={
            "status": "VERIFIED",
            "investigation_outcome": "Overpricing confirmed against the official maximum.",
        },
    )
    history = client.get(
        f"/api/v1/admin/price-reports/{report_id}/history",
        headers=admin_headers,
    )
    analytics = client.get("/api/v1/admin/price-analytics", headers=admin_headers)

    assert invalid_transition.status_code == 409
    assert under_review.status_code == 200
    assert investigating.status_code == 200
    assert missing_outcome.status_code == 422
    assert verified.status_code == 200
    assert verified.json()["verified_at"] is not None
    assert len(history.json()) == 4
    assert history.json()[-1]["new_status"] == "VERIFIED"
    analytics_data = analytics.json()
    assert analytics_data["products_with_active_prices"] == 1
    assert analytics_data["customer_price_reports"] == 1
    assert analytics_data["reports_awaiting_investigation"] == 0
    assert analytics_data["verified_overpricing_cases"] == 1
    assert analytics_data["reports_by_category"][0]["count"] == 1
    assert any(city.name in item["name"] for item in analytics_data["reports_by_city"])
    audit = db_session.scalar(
        select(AuditLog).where(
            AuditLog.event_type == "government.price_report.updated",
            AuditLog.resource_id == str(report_id),
        )
    )
    assert audit is not None
    stored = db_session.get(CustomerPriceReport, UUID(report_id))
    assert stored is not None and stored.status == "VERIFIED"
    assert db_session.scalar(
        select(CustomerPriceReportHistory.id).where(
            CustomerPriceReportHistory.report_id == stored.id,
        )
    ) is not None


def test_price_products_and_price_records_are_latest_first_searchable_and_paginated(
    client,
    db_session,
    test_settings,
) -> None:
    admin, admin_headers = add_user(
        db_session,
        test_settings,
        role_name="ADMIN_GOVERNMENT",
    )
    older, _ = add_product_and_location(db_session, admin, name="Older price product")
    newer, _ = add_product_and_location(db_session, admin, name="Newest price product")
    now = datetime.now(UTC)
    older.created_at = now - timedelta(days=2)
    newer.created_at = now
    old_price = ProductPrice(
        product_id=older.id,
        official_mrp="10.00",
        currency="SOS",
        effective_from=now - timedelta(days=2),
        created_at=now - timedelta(days=2),
    )
    new_price = ProductPrice(
        product_id=newer.id,
        official_mrp="12.50",
        currency="SOS",
        effective_from=now,
        created_at=now,
    )
    db_session.add_all([old_price, new_price])
    db_session.commit()

    product_options = client.get(
        "/api/v1/admin/price-products",
        headers=admin_headers,
    )
    first_page = client.get(
        "/api/v1/admin/prices",
        headers=admin_headers,
        params={"page": 1, "page_size": 1},
    )
    second_page = client.get(
        "/api/v1/admin/prices",
        headers=admin_headers,
        params={"page": 2, "page_size": 1},
    )
    searched = client.get(
        "/api/v1/admin/prices",
        headers=admin_headers,
        params={"search": "Newest price product", "page": 1, "page_size": 10},
    )
    category_filtered = client.get(
        "/api/v1/admin/prices",
        headers=admin_headers,
        params={"category_id": str(newer.category_id), "status": "ACTIVE"},
    )

    assert product_options.status_code == 200
    assert product_options.json()[0]["id"] == str(newer.id)
    assert product_options.json()[0]["category_name"]
    assert first_page.status_code == 200
    assert first_page.json()["total"] == 2
    assert first_page.json()["items"][0]["id"] == str(new_price.id)
    assert first_page.json()["items"][0]["product_name"] == newer.name
    assert first_page.json()["items"][0]["category_name"]
    assert second_page.json()["items"][0]["id"] == str(old_price.id)
    assert searched.json()["total"] == 1
    assert searched.json()["items"][0]["product_id"] == str(newer.id)
    assert category_filtered.json()["total"] == 1
    assert category_filtered.json()["items"][0]["product_id"] == str(newer.id)


def test_customer_price_report_requires_current_published_mrp(
    client, db_session, test_settings
) -> None:
    admin, _ = add_user(db_session, test_settings, role_name="ADMIN_GOVERNMENT")
    _, customer_headers = add_user(db_session, test_settings, role_name="CUSTOMER")
    product, city = add_product_and_location(db_session, admin)
    response = submit_price_report(client, customer_headers, product.id, city.id)
    assert response.status_code == 422
    assert "maximum retail price" in response.json()["detail"]
    assert (
        db_session.scalar(
            select(func.count()).select_from(CustomerPriceReport)
        )
        == 0
    )


def test_customer_price_report_accepts_region_without_city(
    client, db_session, test_settings
) -> None:
    admin, admin_headers = add_user(
        db_session, test_settings, role_name="ADMIN_GOVERNMENT"
    )
    _, customer_headers = add_user(db_session, test_settings, role_name="CUSTOMER")
    product, city = add_product_and_location(db_session, admin)
    today = date.today()
    price = client.post(
        "/api/v1/admin/prices",
        headers=admin_headers,
        json=price_payload(product.id, amount="12.50", effective_from=today),
    )
    report = client.post(
        "/api/v1/customer/price-reports",
        headers=customer_headers,
        data={
            "product_id": str(product.id),
            "region_id": str(city.region_id),
            "seller_name": "Regional test shop",
            "actual_price": "14.00",
            "currency": "SOS",
            "description": "Seller requested more than the official maximum price.",
            "report_date": today.isoformat(),
        },
    )

    assert price.status_code == 201
    assert report.status_code == 201
    assert report.json()["city"] is None
    assert report.json()["region"] == city.region.name
