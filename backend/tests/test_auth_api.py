from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

from sqlalchemy import select

from app.api.v1.auth import MAX_LOGIN_FAILURES_PER_IP
from app.models import (
    AuditLog,
    AuthSession,
    Manufacturer,
    Product,
    ProductBatch,
    ProductCategory,
    ProductScan,
    ProductSerial,
    Role,
    SecurityAlert,
    User,
)
from app.security import create_access_token, hash_password

ADMIN_USERNAME = "government-admin"
ADMIN_PASSWORD = "Strong-government-password-41"


def create_user(db_session, username: str, role_name: str, password: str = ADMIN_PASSWORD) -> User:
    role = db_session.scalar(select(Role).where(Role.name == role_name))
    if role is None:
        role = Role(name=role_name)
        db_session.add(role)
    user = User(username=username, password_hash=hash_password(password), roles=[role])
    db_session.add(user)
    db_session.commit()
    return user


def login(client) -> dict:
    response = client.post(
        "/api/v1/auth/login",
        json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD},
    )
    assert response.status_code == 200
    return response.json()


def test_database_health_checks_configured_database(client) -> None:
    response = client.get("/api/v1/health/database")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "connected"}


def test_admin_login_returns_rotating_tokens_and_protected_profile(client, db_session) -> None:
    create_user(db_session, ADMIN_USERNAME, "ADMIN_GOVERNMENT")

    tokens = login(client)
    profile = client.get(
        "/api/v1/admin/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )

    assert tokens["token_type"] == "bearer"
    assert tokens["expires_in"] > 0
    assert tokens["refresh_token"]
    assert profile.status_code == 200
    assert profile.json() == {
        "username": ADMIN_USERNAME,
        "roles": ["ADMIN_GOVERNMENT"],
    }
    assert db_session.scalar(select(AuditLog).where(AuditLog.event_type == "auth.login_succeeded"))


def test_admin_endpoint_rejects_anonymous_and_customer_accounts(
    client, db_session, test_settings
) -> None:
    anonymous = client.get("/api/v1/admin/me")
    customer = create_user(db_session, "customer-account", "CUSTOMER")
    customer_session = AuthSession(
        user_id=customer.id,
        expires_at=datetime.now(UTC) + timedelta(days=1),
    )
    db_session.add(customer_session)
    db_session.commit()
    customer_token, _ = create_access_token(
        customer.id,
        customer_session.id,
        test_settings,
    )
    forbidden = client.get(
        "/api/v1/admin/me",
        headers={"Authorization": f"Bearer {customer_token}"},
    )

    assert anonymous.status_code == 401
    assert forbidden.status_code == 403


def test_customer_cannot_obtain_government_login_tokens(client, db_session) -> None:
    create_user(db_session, ADMIN_USERNAME, "CUSTOMER")

    response = client.post(
        "/api/v1/auth/login",
        json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD},
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid username or password"
    assert db_session.scalar(select(AuditLog).where(AuditLog.event_type == "auth.login_denied"))


def test_refresh_rotates_tokens_and_detects_reuse(client, db_session) -> None:
    create_user(db_session, ADMIN_USERNAME, "ADMIN_GOVERNMENT")
    original = login(client)

    refresh_response = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": original["refresh_token"]},
    )
    rotated = refresh_response.json()
    reuse_response = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": original["refresh_token"]},
    )
    revoked_profile = client.get(
        "/api/v1/admin/me",
        headers={"Authorization": f"Bearer {rotated['access_token']}"},
    )

    assert refresh_response.status_code == 200
    assert rotated["refresh_token"] != original["refresh_token"]
    assert reuse_response.status_code == 401
    assert revoked_profile.status_code == 401


def test_logout_revokes_the_active_session(client, db_session) -> None:
    create_user(db_session, ADMIN_USERNAME, "ADMIN_GOVERNMENT")
    tokens = login(client)

    logout_response = client.post(
        "/api/v1/auth/logout",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    revoked_profile = client.get(
        "/api/v1/admin/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )

    assert logout_response.status_code == 204
    assert revoked_profile.status_code == 401
    assert db_session.scalar(select(AuditLog).where(AuditLog.event_type == "auth.logout"))


def test_login_failures_are_audited_and_lock_the_account(client, db_session) -> None:
    create_user(db_session, ADMIN_USERNAME, "ADMIN_GOVERNMENT")

    responses = [
        client.post(
            "/api/v1/auth/login",
            json={"username": ADMIN_USERNAME, "password": "incorrect-password"},
        )
        for _ in range(5)
    ]
    locked_login = client.post(
        "/api/v1/auth/login",
        json={"username": ADMIN_USERNAME, "password": ADMIN_PASSWORD},
    )

    assert all(response.status_code == 401 for response in responses)
    assert locked_login.status_code == 401
    assert db_session.scalar(select(User).where(User.username == ADMIN_USERNAME)).locked_until
    assert db_session.scalar(select(AuditLog).where(AuditLog.event_type == "auth.login_locked"))


def test_login_ip_rate_limit_covers_admin_and_customer_routes(client, db_session) -> None:
    event_types = ("auth.login_failed", "customer.auth.login_failed")
    db_session.add_all(
        [
            AuditLog(event_type=event_types[index % len(event_types)], ip_address="testclient")
            for index in range(MAX_LOGIN_FAILURES_PER_IP)
        ]
    )
    db_session.commit()

    admin_login = client.post(
        "/api/v1/auth/login",
        json={"username": ADMIN_USERNAME, "password": "incorrect-password"},
    )
    customer_login = client.post(
        "/api/v1/auth/customer/login",
        json={"identifier": "+252611234567", "password": "incorrect-password"},
    )

    assert admin_login.status_code == 429
    assert customer_login.status_code == 429
    assert admin_login.headers["retry-after"] == "900"


def test_admin_dashboard_uses_database_empty_states(client, db_session) -> None:
    create_user(db_session, ADMIN_USERNAME, "ADMIN_GOVERNMENT")
    tokens = login(client)

    response = client.get(
        "/api/v1/admin/dashboard",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "stats": {
            "total_products": 0,
            "scans_last_7_days": 0,
            "open_security_alerts": 0,
            "expired_batches": 0,
        },
        "scan_activity": [],
        "product_status": {
            "registered": 0,
            "published": 0,
            "pending_review": 0,
            "rejected": 0,
            "suspended": 0,
            "recalled": 0,
        },
        "workflow_progress": {
            "submitted_products": 0,
            "total_products": 0,
            "decided_products": 0,
            "total_submitted_products": 0,
            "inspected_batches": 0,
            "total_batches": 0,
        },
        "recent_scans": [],
    }


def test_admin_dashboard_reports_only_real_verified_scan_activity(client, db_session) -> None:
    admin = create_user(db_session, ADMIN_USERNAME, "ADMIN_GOVERNMENT")
    category = ProductCategory(name="Test category")
    manufacturer = Manufacturer(name="Test manufacturer")
    db_session.add_all([category, manufacturer])
    db_session.flush()
    product = Product(
        product_code=f"TEST-{uuid4().hex[:12]}",
        serial_number=f"HP-{uuid4().hex[:12]}",
        name="Test product",
        category_id=category.id,
        manufacturer_id=manufacturer.id,
        created_by_user_id=admin.id,
        approval_status="APPROVED",
    )
    db_session.add(product)
    db_session.flush()
    batch = ProductBatch(
        product_id=product.id,
        batch_code="TEST-BATCH",
        expiry_date=date(2020, 1, 1),
    )
    db_session.add(batch)
    db_session.flush()
    serial = ProductSerial(batch_id=batch.id, serial_number=f"TEST-{uuid4().hex}")
    db_session.add(serial)
    db_session.flush()
    now = datetime.now(UTC)
    db_session.add_all(
        [
            ProductScan(
                product_serial_id=serial.id,
                result="VERIFIED",
                scanned_at=now - timedelta(hours=2),
            ),
            ProductScan(
                product_serial_id=serial.id,
                result="SUSPICIOUS",
                scanned_at=now - timedelta(hours=1),
            ),
            SecurityAlert(
                product_id=product.id,
                alert_type="TEST_ALERT",
                severity="LOW",
                status="OPEN",
                description="Test alert",
            ),
        ]
    )
    db_session.commit()
    tokens = login(client)

    response = client.get(
        "/api/v1/admin/dashboard",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    dashboard = response.json()

    assert response.status_code == 200
    assert dashboard["stats"] == {
        "total_products": 1,
        "scans_last_7_days": 1,
        "open_security_alerts": 1,
        "expired_batches": 1,
    }
    assert dashboard["product_status"] == {
        "registered": 0,
        "published": 1,
        "pending_review": 0,
        "rejected": 0,
        "suspended": 0,
        "recalled": 0,
    }
    assert dashboard["workflow_progress"] == {
        "submitted_products": 1,
        "total_products": 1,
        "decided_products": 1,
        "total_submitted_products": 1,
        "inspected_batches": 0,
        "total_batches": 1,
    }
    assert dashboard["scan_activity"][0]["count"] == 1
    assert dashboard["recent_scans"][0]["result"] == "SUSPICIOUS"
    assert dashboard["recent_scans"][0]["product"] == "Test product"
