from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.config import Settings
from app.models import (
    AuditLog,
    City,
    CustomerProfile,
    Importer,
    Manufacturer,
    PhoneOtpChallenge,
    Product,
    ProductBatch,
    ProductCategory,
    ProductPrice,
    ProductQrCode,
    ProductRecall,
    ProductSerial,
    Region,
    Role,
    User,
)
from app.security import hash_password

CUSTOMER_PASSWORD = "Strong-customer-password-41"


def create_location(db_session):
    region = Region(name=f"Test region {uuid4().hex[:8]}")
    city = City(region=region, name=f"Test city {uuid4().hex[:8]}")
    db_session.add(city)
    db_session.commit()
    return city


def register_customer(client, phone_number: str = "+252611234567"):
    email = f"{uuid4().hex[:10]}@example.org"
    response = client.post(
        "/api/v1/auth/customer/register",
        json={
            "full_name": "Test Customer",
            "phone_number": phone_number,
            "email": email,
            "password": CUSTOMER_PASSWORD,
            "confirm_password": CUSTOMER_PASSWORD,
            "terms_accepted": True,
            "privacy_accepted": True,
        },
    )
    assert response.status_code == 202
    otp_code = client.test_email_outbox[email][-1]
    verified = client.post(
        "/api/v1/auth/customer/email-verification/verify",
        json={"email": email, "otp_code": otp_code},
    )
    assert verified.status_code == 200
    login = client.post(
        "/api/v1/auth/customer/login",
        json={"phone_number": phone_number, "password": CUSTOMER_PASSWORD},
    )
    assert login.status_code == 200
    return login.json()


def add_admin(db_session) -> User:
    role = Role(name="ADMIN_GOVERNMENT")
    admin = User(
        username=f"admin-{uuid4().hex[:8]}",
        password_hash=hash_password("Strong-government-password-41"),
        roles=[role],
    )
    db_session.add(admin)
    db_session.commit()
    return admin


def add_product(db_session, admin: User, status: str, *, active: bool = True) -> Product:
    category = ProductCategory(name=f"Category {uuid4().hex[:8]}")
    manufacturer = Manufacturer(name=f"Manufacturer {uuid4().hex[:8]}")
    db_session.add_all([category, manufacturer])
    db_session.flush()
    product = Product(
        product_code=f"TEST-{uuid4().hex[:10]}",
        serial_number=f"HP-{uuid4().hex[:10]}",
        name=f"Product {uuid4().hex[:8]}",
        brand="Sample brand",
        category_id=category.id,
        manufacturer_id=manufacturer.id,
        country_of_origin="Somalia",
        created_by_user_id=admin.id,
        approval_status=status,
        is_active=active,
    )
    db_session.add(product)
    db_session.commit()
    return product


def test_customer_registration_login_logout_and_role_isolation(
    client, db_session
) -> None:
    registered = register_customer(client)
    access_token = registered["access_token"]
    headers = {"Authorization": f"Bearer {access_token}"}
    assert "refresh_token" not in registered

    profile = client.get("/api/v1/customer/me", headers=headers)
    admin_api = client.get("/api/v1/admin/me", headers=headers)
    admin_login = client.post(
        "/api/v1/auth/login",
        json={"username": "+252611234567", "password": CUSTOMER_PASSWORD},
    )
    customer_login = client.post(
        "/api/v1/auth/customer/login",
        json={
            "phone_number": "+252611234567",
            "password": CUSTOMER_PASSWORD,
            "remember_me": True,
        },
    )
    login_cookie = customer_login.headers["set-cookie"].lower()
    email_login = client.post(
        "/api/v1/auth/customer/login",
        json={
            "identifier": registered["profile"]["email"].upper(),
            "password": CUSTOMER_PASSWORD,
        },
    )
    username_login = client.post(
        "/api/v1/auth/customer/login",
        json={
            "identifier": registered["profile"]["username"].upper(),
            "password": CUSTOMER_PASSWORD,
        },
    )
    incorrect_password = client.post(
        "/api/v1/auth/customer/login",
        json={"identifier": "+252611234567", "password": "incorrect-password"},
    )
    unknown_login = client.post(
        "/api/v1/auth/customer/login",
        json={"identifier": "unknown@example.org", "password": CUSTOMER_PASSWORD},
    )
    unknown_phone_login = client.post(
        "/api/v1/auth/customer/login",
        json={"identifier": "+252611199999", "password": CUSTOMER_PASSWORD},
    )
    empty_login = client.post(
        "/api/v1/auth/customer/login",
        json={"identifier": "", "password": ""},
    )
    refreshed = client.post("/api/v1/auth/customer/refresh")
    rotated_headers = {"Authorization": f"Bearer {refreshed.json()['access_token']}"}
    logout = client.post("/api/v1/auth/customer/logout", headers=rotated_headers)
    login_after_logout = client.post(
        "/api/v1/auth/customer/login",
        json={"identifier": "+252611234567", "password": CUSTOMER_PASSWORD},
    )
    registration_session_profile = client.get("/api/v1/customer/me", headers=headers)
    rotated_profile = client.get("/api/v1/customer/me", headers=rotated_headers)

    assert profile.status_code == 200
    assert profile.json()["phone_verified_at"] is None
    assert profile.json()["city"] is None
    assert admin_api.status_code == 403
    assert admin_login.status_code == 401
    assert customer_login.status_code == 200
    assert "refresh_token" not in customer_login.json()
    assert "httponly" in login_cookie
    assert "max-age=" in login_cookie
    assert "samesite=lax" in login_cookie
    assert email_login.status_code == 200
    assert username_login.status_code == 200
    assert incorrect_password.status_code == 401
    assert unknown_login.status_code == 401
    assert unknown_phone_login.status_code == 401
    assert empty_login.status_code == 422
    assert refreshed.status_code == 200
    assert logout.status_code == 204
    assert login_after_logout.status_code == 200
    assert "max-age=0" in logout.headers["set-cookie"].lower()
    assert registration_session_profile.status_code == 200
    assert rotated_profile.status_code == 401
    registration_audit = db_session.scalar(
        select(AuditLog).where(AuditLog.event_type == "customer.auth.registered")
    )
    assert registration_audit is not None
    assert registration_audit.event_metadata["terms_accepted"] is True
    assert registration_audit.event_metadata["privacy_accepted"] is True


def test_inactive_customer_cannot_sign_in(client, db_session) -> None:
    username = f"inactive-{uuid4().hex[:8]}"
    user = User(
        username=username,
        password_hash=hash_password(CUSTOMER_PASSWORD),
        is_active=False,
        roles=[Role(name="CUSTOMER")],
        customer_profile=CustomerProfile(
            display_name="Inactive Customer",
            phone_number="+252611199992",
            email=f"{uuid4().hex[:10]}@example.org",
            email_verified_at=datetime.now(UTC),
        ),
    )
    db_session.add(user)
    db_session.commit()

    response = client.post(
        "/api/v1/auth/customer/login",
        json={"identifier": username, "password": CUSTOMER_PASSWORD},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid username or password"


def test_duplicate_registration_is_non_enumerating_and_does_not_duplicate_accounts(
    client, db_session
) -> None:
    registered = register_customer(client)
    email = registered["profile"]["email"]
    users_before = db_session.scalar(select(func.count(User.id)))
    payload = {
        "full_name": "Duplicate Contact Customer",
        "email": email,
        "phone_number": "+252611199991",
        "password": CUSTOMER_PASSWORD,
        "confirm_password": CUSTOMER_PASSWORD,
        "terms_accepted": True,
        "privacy_accepted": True,
    }

    duplicate_email = client.post(
        "/api/v1/auth/customer/register",
        json={**payload, "email": email.upper()},
    )
    duplicate_phone = client.post(
        "/api/v1/auth/customer/register",
        json={**payload, "email": f"{uuid4().hex[:10]}@example.org", "phone_number": "+252611234567"},
    )

    assert duplicate_email.status_code == 202
    assert duplicate_phone.status_code == 202
    assert duplicate_email.json() == duplicate_phone.json()
    assert db_session.scalar(select(func.count(User.id))) == users_before


def test_registration_assigns_only_customer_role(client, db_session) -> None:
    attempted_role_escalation = client.post(
        "/api/v1/auth/customer/register",
        json={
            "full_name": "Role Escalation Test",
            "email": f"{uuid4().hex[:10]}@example.org",
            "phone_number": "+252611122233",
            "password": CUSTOMER_PASSWORD,
            "confirm_password": CUSTOMER_PASSWORD,
            "terms_accepted": True,
            "privacy_accepted": True,
            "role_name": "ADMIN_GOVERNMENT",
        },
    )
    registered = register_customer(client)
    user = db_session.scalar(select(User).where(User.username == registered["profile"]["username"]))

    assert attempted_role_escalation.status_code == 422
    assert user is not None
    assert {role.name for role in user.roles} == {"CUSTOMER"}


def test_registration_rejects_mismatched_password_confirmation(client, db_session) -> None:
    response = client.post(
        "/api/v1/auth/customer/register",
        json={
            "full_name": "Password Test Customer",
            "phone_number": "+252611122233",
            "email": f"{uuid4().hex[:10]}@example.org",
            "password": CUSTOMER_PASSWORD,
            "confirm_password": "Different-password-52",
            "terms_accepted": True,
            "privacy_accepted": True,
        },
    )

    assert response.status_code == 422
    assert db_session.scalar(
        select(CustomerProfile).where(CustomerProfile.phone_number == "+252611122233")
    ) is None


def test_phone_password_reset_revoke_sessions_and_login_with_new_password(
    client,
    db_session,
    monkeypatch,
) -> None:
    registered = register_customer(client)
    old_access = registered["access_token"]
    sent_codes = []

    def capture_sms(_phone_number, otp_code, _settings):
        sent_codes.append(otp_code)
        return True

    monkeypatch.setattr("app.api.v1.customers._send_sms", capture_sms)
    request_reset = client.post(
        "/api/v1/auth/customer/password-reset/request",
        json={"identifier": "+252611234567"},
    )
    assert request_reset.status_code == 200
    assert len(sent_codes) == 1
    otp_code = sent_codes[0]

    reset = client.post(
        "/api/v1/auth/customer/password-reset/confirm",
        json={
            "identifier": "+252611234567",
            "otp_code": otp_code,
            "new_password": "Reset-customer-password-52",
            "confirm_password": "Reset-customer-password-52",
        },
    )
    old_password_login = client.post(
        "/api/v1/auth/customer/login",
        json={"phone_number": "+252611234567", "password": CUSTOMER_PASSWORD},
    )
    new_password_login = client.post(
        "/api/v1/auth/customer/login",
        json={
            "phone_number": "+252611234567",
            "password": "Reset-customer-password-52",
        },
    )
    old_session_profile = client.get(
        "/api/v1/customer/me",
        headers={"Authorization": f"Bearer {old_access}"},
    )

    assert "development_code" not in request_reset.json()
    assert "Development" not in request_reset.json()["message"]
    assert reset.status_code == 200
    assert reset.json()["message"].startswith("Password reset successfully")
    assert old_password_login.status_code == 401
    assert new_password_login.status_code == 200
    assert old_session_profile.status_code == 401


def test_customer_refresh_reuse_revokes_the_customer_session(client, db_session) -> None:
    register_customer(client)
    client.post(
        "/api/v1/auth/customer/login",
        json={"phone_number": "+252611234567", "password": CUSTOMER_PASSWORD},
    )
    original_refresh = client.cookies.get("hubiye_customer_refresh")
    assert original_refresh
    client.cookies.set("hubiye_customer_refresh", original_refresh)
    rotated = client.post(
        "/api/v1/auth/customer/refresh",
    )
    client.cookies.set("hubiye_customer_refresh", original_refresh)
    reuse = client.post(
        "/api/v1/auth/customer/refresh",
    )
    profile = client.get(
        "/api/v1/customer/me",
        headers={"Authorization": f"Bearer {rotated.json()['access_token']}"},
    )

    assert rotated.status_code == 200
    assert reuse.status_code == 401
    assert profile.status_code == 401


def test_customer_can_edit_profile_and_revoke_all_sessions(client, db_session) -> None:
    next_city = create_location(db_session)
    registered = register_customer(client)
    second_login = client.post(
        "/api/v1/auth/customer/login",
        json={"identifier": registered["profile"]["email"], "password": CUSTOMER_PASSWORD},
    )
    headers = {"Authorization": f"Bearer {registered['access_token']}"}

    sessions = client.get("/api/v1/customer/sessions", headers=headers)
    updated = client.patch(
        "/api/v1/customer/profile",
        headers=headers,
        json={"full_name": "Updated Customer", "city_id": str(next_city.id)},
    )
    profile_alias = client.get("/api/v1/customer/profile", headers=headers)
    revoked = client.post("/api/v1/customer/sessions/revoke-all", headers=headers)
    first_session_after_revoke = client.get("/api/v1/customer/me", headers=headers)
    second_headers = {
        "Authorization": f"Bearer {second_login.json()['access_token']}"
    }
    second_session_after_revoke = client.get(
        "/api/v1/customer/me", headers=second_headers
    )

    assert second_login.status_code == 200
    assert sessions.status_code == 200
    assert len(sessions.json()) == 2
    assert sum(row["is_current"] for row in sessions.json()) == 1
    assert updated.status_code == 200
    assert updated.json()["full_name"] == "Updated Customer"
    assert updated.json()["city"] == next_city.name
    assert profile_alias.status_code == 200
    assert revoked.status_code == 204
    assert first_session_after_revoke.status_code == 401
    assert second_session_after_revoke.status_code == 401


def test_customer_password_change_revokes_other_sessions(client, db_session) -> None:
    registered = register_customer(client)
    headers = {"Authorization": f"Bearer {registered['access_token']}"}

    failed_change = client.post(
        "/api/v1/customer/password",
        headers=headers,
        json={"current_password": "wrong-password", "new_password": "Another-strong-password-52"},
    )
    changed = client.post(
        "/api/v1/customer/password",
        headers=headers,
        json={
            "current_password": CUSTOMER_PASSWORD,
            "new_password": "Another-strong-password-52",
        },
    )
    old_password_login = client.post(
        "/api/v1/auth/customer/login",
        json={"phone_number": "+252611234567", "password": CUSTOMER_PASSWORD},
    )
    new_password_login = client.post(
        "/api/v1/auth/customer/login",
        json={"phone_number": "+252611234567", "password": "Another-strong-password-52"},
    )

    assert failed_change.status_code == 400
    assert changed.status_code == 204
    assert old_password_login.status_code == 401
    assert new_password_login.status_code == 200


def test_customer_only_endpoints_reject_admin_accounts(client, db_session) -> None:
    admin = add_admin(db_session)
    login = client.post(
        "/api/v1/auth/login",
        json={"username": admin.username, "password": "Strong-government-password-41"},
    )
    response = client.get(
        "/api/v1/customer/me",
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
    )

    assert login.status_code == 200
    assert response.status_code == 403


def test_mock_sms_provider_is_rejected_in_production() -> None:
    with pytest.raises(ValueError, match="not allowed in production"):
        Settings(
            database_url="postgresql+psycopg://test:test@127.0.0.1:3030/test",
            jwt_secret_key="unit-test-signing-key-with-at-least-32-characters",
            app_environment="production",
            sms_provider="mock",
        )


def test_registration_requires_email_then_verifies_before_customer_login(
    client,
    db_session,
) -> None:
    phone_number = "+252611199991"
    payload = {
        "full_name": "Phone Customer",
        "phone_number": phone_number,
        "email": f"{uuid4().hex[:10]}@example.org",
        "password": CUSTOMER_PASSWORD,
        "confirm_password": CUSTOMER_PASSWORD,
        "terms_accepted": True,
        "privacy_accepted": True,
    }
    phone_only = client.post(
        "/api/v1/auth/customer/register",
        json={key: value for key, value in payload.items() if key != "email"},
    )
    email_only = client.post(
        "/api/v1/auth/customer/register",
        json={key: value for key, value in payload.items() if key != "phone_number"},
    )
    registered = client.post("/api/v1/auth/customer/register", json=payload)
    profile = db_session.scalar(
        select(CustomerProfile).where(CustomerProfile.phone_number == phone_number)
    )
    login_before_verify = client.post(
        "/api/v1/auth/customer/login",
        json={"identifier": phone_number, "password": CUSTOMER_PASSWORD},
    )
    otp_code = client.test_email_outbox[payload["email"]][-1]
    verification = client.post(
        "/api/v1/auth/customer/email-verification/verify",
        json={"email": payload["email"], "otp_code": otp_code},
    )
    login_after_verify = client.post(
        "/api/v1/auth/customer/login",
        json={"identifier": phone_number, "password": CUSTOMER_PASSWORD},
    )
    customer_profile = client.get(
        "/api/v1/customer/me",
        headers={"Authorization": f"Bearer {login_after_verify.json()['access_token']}"},
    )

    assert phone_only.status_code == 422
    assert email_only.status_code == 422
    assert registered.status_code == 202
    assert registered.json()["resend_after_seconds"] == 60
    assert login_before_verify.status_code == 403
    assert profile is not None
    assert profile.email_verified_at is None
    assert verification.status_code == 200
    assert login_after_verify.status_code == 200
    assert profile is not None
    assert profile.phone_verified_at is None
    assert db_session.scalar(select(Role).where(Role.name == "CUSTOMER")) is not None
    assert customer_profile.status_code == 200
    assert db_session.scalar(select(PhoneOtpChallenge)) is None
    assert client.post(
        "/api/v1/auth/customer/otp",
        json={"phone_number": phone_number},
    ).status_code == 404


def test_registration_rejects_invalid_email_phone_and_weak_password(client) -> None:
    payload = {
        "full_name": "Validation Test Customer",
        "email": "valid@example.org",
        "phone_number": "+252611199991",
        "password": CUSTOMER_PASSWORD,
        "confirm_password": CUSTOMER_PASSWORD,
        "terms_accepted": True,
        "privacy_accepted": True,
    }

    invalid_email = client.post(
        "/api/v1/auth/customer/register",
        json={**payload, "email": "not-an-email", "phone_number": "+252611199992"},
    )
    invalid_phone = client.post(
        "/api/v1/auth/customer/register",
        json={**payload, "email": "other@example.org", "phone_number": "611199993"},
    )
    weak_password = client.post(
        "/api/v1/auth/customer/register",
        json={
            **payload,
            "email": "weak@example.org",
            "phone_number": "+252611199994",
            "password": "weakpasswordonly",
            "confirm_password": "weakpasswordonly",
        },
    )

    assert invalid_email.status_code == 422
    assert invalid_phone.status_code == 422
    assert weak_password.status_code == 422


def test_public_catalog_exposes_only_approved_active_products(client, db_session) -> None:
    admin = add_admin(db_session)
    location = create_location(db_session)
    published = add_product(db_session, admin, "APPROVED")
    published.importer = Importer(name=f"Public importer {uuid4().hex[:8]}")
    published.available_cities.append(location)
    published_batch = ProductBatch(
        product_id=published.id,
        batch_code="PUBLIC-BATCH",
        manufacture_date=date(2029, 1, 1),
        expiry_date=date(2030, 1, 1),
        quantity=1,
        quality_status="PASSED",
        inspection_status="PASSED",
    )
    unpublished_batches = [
        ProductBatch(
            product_id=published.id,
            batch_code="PENDING-BATCH",
            quality_status="PENDING",
            inspection_status="PENDING",
        ),
        ProductBatch(
            product_id=published.id,
            batch_code="FAILED-BATCH",
            quality_status="FAILED",
            inspection_status="FAILED",
        ),
    ]
    db_session.add_all([published_batch, *unpublished_batches])
    db_session.flush()
    db_session.add(ProductSerial(batch_id=published_batch.id, serial_number="PRIVATE-SERIAL"))
    db_session.add(
        ProductPrice(
            product_id=published.id,
            official_mrp=12.50,
            currency="USD",
            effective_from=datetime.now(UTC) - timedelta(days=1),
        )
    )
    db_session.add(
        ProductQrCode(
            product_id=published.id,
            token_hash=uuid4().hex * 2,
            image_path="public-product-qr.png",
            qr_active=True,
        )
    )
    pending = add_product(db_session, admin, "PENDING_REVIEW")
    inactive = add_product(db_session, admin, "APPROVED", active=False)
    without_optional_relations = add_product(db_session, admin, "APPROVED")
    db_session.commit()

    response = client.get(
        "/api/v1/public/products",
        params={"city_id": str(location.id), "category": published.category.name},
    )
    detail = client.get(f"/api/v1/public/products/{published.id}")
    hidden_pending = client.get(f"/api/v1/public/products/{pending.id}")
    hidden_inactive = client.get(f"/api/v1/public/products/{inactive.id}")
    without_optional_detail = client.get(
        f"/api/v1/public/products/{without_optional_relations.id}"
    )

    assert response.status_code == 200
    assert [item["id"] for item in response.json()["items"]] == [str(published.id)]
    assert response.json()["items"][0]["official_mrp"] == "12.50"
    assert response.json()["items"][0]["product_code"] == published.product_code
    assert response.json()["items"][0]["importer"] == published.importer.name
    assert response.json()["items"][0]["qr_verification_available"] is True
    assert detail.status_code == 200
    public_detail = detail.json()
    assert public_detail["product_code"] == published.product_code
    assert public_detail["importer"] == published.importer.name
    assert public_detail["qr_verification_available"] is True
    assert "image_path" not in public_detail
    assert "token_hash" not in str(public_detail)
    assert "inspections" not in public_detail
    assert "PRIVATE-SERIAL" not in str(public_detail)
    assert public_detail["batches"] == [
        {
            "batch_code": "PUBLIC-BATCH",
            "manufacture_date": "2029-01-01",
            "expiry_date": "2030-01-01",
        }
    ]
    assert hidden_pending.status_code == 404
    assert hidden_inactive.status_code == 404
    assert without_optional_detail.status_code == 200
    assert without_optional_detail.json()["importer"] is None
    assert without_optional_detail.json()["qr_verification_available"] is False


def test_public_catalog_searches_product_code_and_paginates_latest(
    client, db_session
) -> None:
    admin = add_admin(db_session)
    rice_category = ProductCategory(name="Rice")
    brown_rice_category = ProductCategory(name="Brown Rice")
    db_session.add_all([rice_category, brown_rice_category])
    db_session.flush()
    rice = add_product(db_session, admin, "APPROVED")
    brown_rice = add_product(db_session, admin, "APPROVED")
    rice.category = rice_category
    brown_rice.category = brown_rice_category
    db_session.commit()

    by_code = client.get(
        "/api/v1/public/products",
        params={"query": rice.product_code},
    )
    exact_category = client.get(
        "/api/v1/public/products",
        params={"category": "Rice"},
    )
    first_page = client.get(
        "/api/v1/public/products/latest",
        params={"page": 1, "page_size": 1},
    )
    second_page = client.get(
        "/api/v1/public/products/latest",
        params={"page": 2, "page_size": 1},
    )

    assert by_code.status_code == 200
    assert [row["product_code"] for row in by_code.json()["items"]] == [rice.product_code]
    assert [row["id"] for row in exact_category.json()["items"]] == [str(rice.id)]
    assert first_page.json()["page"] == 1
    assert second_page.json()["page"] == 2
    assert first_page.json()["total"] == second_page.json()["total"] == 2
    assert first_page.json()["items"][0]["id"] != second_page.json()["items"][0]["id"]


def test_government_city_assignment_is_protected_and_powers_public_filters(
    client, db_session
) -> None:
    admin = add_admin(db_session)
    city = create_location(db_session)
    product = add_product(db_session, admin, "APPROVED")
    anonymous = client.put(
        f"/api/v1/admin/products/{product.id}/cities",
        json={"city_ids": [str(city.id)]},
    )
    login = client.post(
        "/api/v1/auth/login",
        json={"username": admin.username, "password": "Strong-government-password-41"},
    )
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    assigned = client.put(
        f"/api/v1/admin/products/{product.id}/cities",
        headers=headers,
        json={"city_ids": [str(city.id)]},
    )
    public = client.get(
        "/api/v1/public/products/latest",
        params={"city_id": str(city.id)},
    )
    region_products = client.get(
        "/api/v1/public/products/latest",
        params={"region_id": str(city.region_id)},
    )
    audit = db_session.scalar(
        select(AuditLog).where(AuditLog.event_type == "product.locations_updated")
    )

    assert anonymous.status_code == 401
    assert assigned.status_code == 200
    assert assigned.json()["cities"][0]["id"] == str(city.id)
    assert [item["id"] for item in public.json()["items"]] == [str(product.id)]
    assert [item["id"] for item in region_products.json()["items"]] == [str(product.id)]
    assert audit is not None


def test_customer_dashboard_saved_products_and_report_use_real_records(
    client, db_session
) -> None:
    registered = register_customer(client)
    headers = {"Authorization": f"Bearer {registered['access_token']}"}
    admin = add_admin(db_session)
    published = add_product(db_session, admin, "APPROVED")
    saved = client.post(
        f"/api/v1/customer/saved-products/{published.id}",
        headers=headers,
    )
    report = client.post(
        "/api/v1/customer/reports",
        headers=headers,
        json={
            "product_id": str(published.id),
            "report_type": "PRODUCT_QUALITY",
            "description": "The package appears damaged and should be reviewed.",
        },
    )
    dashboard = client.get("/api/v1/customer/dashboard", headers=headers)

    assert saved.status_code == 201
    assert saved.json()["product"]["id"] == str(published.id)
    assert report.status_code == 201
    assert report.json()["status"] == "OPEN"
    assert dashboard.status_code == 200
    assert dashboard.json()["recent_scans"] == []
    assert [row["product"]["id"] for row in dashboard.json()["saved_products"]] == [
        str(published.id)
    ]


def test_customer_reports_return_details_only_to_their_owner(client, db_session) -> None:
    first_customer = register_customer(client, "+252611100001")
    second_customer = register_customer(client, "+252611100002")
    admin = add_admin(db_session)
    product = add_product(db_session, admin, "APPROVED")
    first_headers = {"Authorization": f"Bearer {first_customer['access_token']}"}
    second_headers = {"Authorization": f"Bearer {second_customer['access_token']}"}

    created = client.post(
        "/api/v1/customer/reports",
        headers=first_headers,
        json={
            "product_id": str(product.id),
            "report_type": "PRODUCT_QUALITY",
            "description": "The package appears damaged and should be reviewed.",
        },
    )
    first_reports = client.get("/api/v1/customer/reports", headers=first_headers)
    second_reports = client.get("/api/v1/customer/reports", headers=second_headers)

    assert created.status_code == 201
    assert created.json()["product_name"] == product.name
    assert created.json()["report_type"] == "PRODUCT_QUALITY"
    assert first_reports.status_code == second_reports.status_code == 200
    assert [row["id"] for row in first_reports.json()] == [created.json()["id"]]
    assert first_reports.json()[0]["description"] == "The package appears damaged and should be reviewed."
    assert second_reports.json() == []


def test_public_recall_feed_contains_only_announced_recalled_products(
    client, db_session
) -> None:
    admin = add_admin(db_session)
    recalled = add_product(db_session, admin, "RECALLED")
    draft = add_product(db_session, admin, "DRAFT")
    rejected = add_product(db_session, admin, "REJECTED")
    suspended = add_product(db_session, admin, "SUSPENDED")
    db_session.add_all(
        [
            ProductRecall(
                product_id=recalled.id,
                reason="Official recall test",
                announced_by_user_id=admin.id,
            ),
            ProductRecall(
                product_id=draft.id,
                reason="Unpublished recall test",
                announced_by_user_id=admin.id,
            ),
        ]
    )
    db_session.commit()

    response = client.get("/api/v1/public/recalls")
    recalled_detail = client.get(f"/api/v1/public/products/{recalled.id}")
    suspended_detail = client.get(f"/api/v1/public/products/{suspended.id}")
    draft_detail = client.get(f"/api/v1/public/products/{draft.id}")
    rejected_detail = client.get(f"/api/v1/public/products/{rejected.id}")
    catalogue = client.get("/api/v1/public/products", params={"page_size": 50})

    assert response.status_code == 200
    assert len(response.json()) == 1
    assert response.json()[0]["product_name"] == recalled.name
    assert response.json()[0]["brand"] == recalled.brand
    assert response.json()[0]["reason"] == "Official recall test"
    assert response.json()[0]["recorded_at"]
    assert "announced_at" not in response.json()[0]
    assert recalled_detail.status_code == 200
    assert recalled_detail.json()["public_status"] == "RECALLED"
    assert recalled_detail.json()["recall_notices"][0]["reason"] == "Official recall test"
    assert recalled_detail.json()["official_prices"] == []
    assert recalled_detail.json()["batches"] == []
    assert suspended_detail.status_code == 200
    assert suspended_detail.json()["public_status"] == "SUSPENDED"
    assert suspended_detail.json()["recall_notices"] == []
    assert draft_detail.status_code == 404
    assert rejected_detail.status_code == 404
    listed_ids = {row["id"] for row in catalogue.json()["items"]}
    assert str(recalled.id) not in listed_ids
    assert str(suspended.id) not in listed_ids
    assert str(draft.id) not in listed_ids
    assert str(rejected.id) not in listed_ids
