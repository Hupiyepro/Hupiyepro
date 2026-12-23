import asyncio
from datetime import UTC, date, datetime, timedelta
from uuid import uuid4

import pytest
from fastapi import HTTPException, Request
from sqlalchemy import select

from app import cli as app_cli
from app.api.v1.auth import MAX_LOGIN_FAILURES_PER_IP, require_government_admin
from app.cli import bootstrap_government_admin
from app.models import (
    AuditLog,
    AuthSession,
    Manufacturer,
    Permission,
    Product,
    ProductBatch,
    ProductCategory,
    ProductScan,
    ProductSerial,
    Role,
    SecurityAlert,
    User,
)
from app.security import create_access_token, hash_password, verify_password

ADMIN_USERNAME = "government-admin"
ADMIN_PASSWORD = "Strong-government-password-41"


def test_unmapped_government_routes_fail_closed() -> None:
    role = Role(
        name="Settings Manager",
        scope="GOVERNMENT",
        is_active=True,
        permissions=[
            Permission(
                key="system_settings.manage",
                module="system_settings",
                action="manage",
                label="Manage system settings",
            )
        ],
    )
    user = User(username="settings-manager", password_hash="unused", roles=[role])
    request = Request(
        {
            "type": "http",
            "method": "GET",
            "scheme": "http",
            "server": ("test", 80),
            "client": ("127.0.0.1", 1234),
            "root_path": "",
            "path": "/api/v1/admin/unmapped",
            "query_string": b"",
            "headers": [],
        }
    )

    with pytest.raises(HTTPException) as error:
        asyncio.run(require_government_admin(request, user))

    assert error.value.status_code == 403


def create_user(db_session, username: str, role_name: str, password: str = ADMIN_PASSWORD) -> User:
    role = db_session.scalar(select(Role).where(Role.name == role_name))
    if role is None:
        role = Role(
            name=role_name,
            scope="CUSTOMER" if role_name == "CUSTOMER" else "GOVERNMENT",
            is_super_admin=role_name == "ADMIN_GOVERNMENT",
        )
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


def test_database_health_reports_missing_application_tables(client, database) -> None:
    with database.begin() as connection:
        connection.exec_driver_sql("DROP TABLE product_qr_codes")

    response = client.get("/api/v1/health/database")

    assert response.status_code == 503
    assert response.json()["detail"] == "Database schema is not up to date"


def test_database_health_allows_configured_vercel_origin(client) -> None:
    response = client.options(
        "/api/v1/public/products",
        headers={
            "Origin": "https://hubiyepro.vercel.app",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "https://hubiyepro.vercel.app"
    assert response.headers["access-control-allow-credentials"] == "true"


def test_create_admin_assigns_active_government_super_admin_and_can_authenticate(
    client,
    db_session,
    monkeypatch,
    capsys,
) -> None:
    role = Role(
        name="CLI Government Super Admin",
        scope="GOVERNMENT",
        is_super_admin=True,
        is_active=True,
    )
    db_session.add(role)
    db_session.commit()

    password = "Local-Test-Admin-Passphrase-924!"
    password_prompts = iter((password, password))
    monkeypatch.setattr(app_cli, "SessionLocal", lambda: db_session)
    monkeypatch.setattr(app_cli, "getpass", lambda _prompt: next(password_prompts))

    app_cli.create_admin(" UserAdmin ")

    user = db_session.scalar(select(User).where(User.username == "useradmin"))
    assert user is not None
    assert user.is_active
    assert len(user.roles) == 1
    assert user.roles[0].id == role.id
    assert user.roles[0].is_super_admin
    assert password not in user.password_hash
    assert capsys.readouterr().out.strip() == "Government administrator 'useradmin' created."

    login_response = client.post(
        "/api/v1/auth/login",
        json={"username": "useradmin", "password": password},
    )
    assert login_response.status_code == 200
    profile = client.get(
        "/api/v1/admin/me",
        headers={"Authorization": f"Bearer {login_response.json()['access_token']}"},
    )
    assert profile.status_code == 200
    assert profile.json()["is_super_admin"] is True
    assert profile.json()["roles"] == ["CLI Government Super Admin"]


def test_create_admin_requires_active_government_super_admin_without_creating_user(
    db_session,
    monkeypatch,
) -> None:
    role = Role(
        name="Inactive Super Admin",
        scope="GOVERNMENT",
        is_super_admin=True,
        is_active=False,
    )
    db_session.add(role)
    db_session.commit()
    password = "Local-Test-Admin-Passphrase-924!"
    password_prompts = iter((password, password))
    monkeypatch.setattr(app_cli, "SessionLocal", lambda: db_session)
    monkeypatch.setattr(app_cli, "getpass", lambda _prompt: next(password_prompts))

    with pytest.raises(SystemExit, match="Active Government Super Admin role is missing"):
        app_cli.create_admin("useradmin")

    assert db_session.scalar(select(User.id).where(User.username == "useradmin")) is None


def test_create_admin_refuses_duplicate_username_without_creating_another_user(
    db_session,
    monkeypatch,
) -> None:
    role = Role(name="Existing Role", scope="GOVERNMENT", is_super_admin=True, is_active=True)
    existing_user = User(username="useradmin", password_hash="already-hashed", roles=[role])
    db_session.add(existing_user)
    db_session.commit()
    password = "Local-Test-Admin-Passphrase-924!"
    password_prompts = iter((password, password))
    monkeypatch.setattr(app_cli, "SessionLocal", lambda: db_session)
    monkeypatch.setattr(app_cli, "getpass", lambda _prompt: next(password_prompts))

    with pytest.raises(SystemExit, match="already exists"):
        app_cli.create_admin("USERADMIN")

    assert db_session.scalar(
        select(User.id).where(User.username == "useradmin")
    ) == existing_user.id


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
        "permissions": [],
        "is_super_admin": True,
        "must_change_password": False,
    }
    assert db_session.scalar(select(AuditLog).where(AuditLog.event_type == "auth.login_succeeded"))


def test_temporary_admin_requires_password_change_before_protected_access(
    client,
    db_session,
) -> None:
    role = Role(
        name="bootstrap-test-admin",
        scope="GOVERNMENT",
        permissions=[
            Permission(
                key="dashboard.view",
                module="dashboard",
                action="view",
                label="View dashboard",
            )
        ],
    )
    temporary_password = "Temporary-Bootstrap-Password-41"
    user = User(
        username="bootstrap-test",
        password_hash=hash_password(temporary_password),
        must_change_password=True,
        roles=[role],
    )
    db_session.add(user)
    db_session.commit()

    login_response = client.post(
        "/api/v1/auth/login",
        json={"username": user.username, "password": temporary_password},
    )
    token = login_response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    blocked_dashboard = client.get("/api/v1/admin/dashboard", headers=headers)
    profile_before_change = client.get("/api/v1/admin/me", headers=headers)
    new_password = "New-Government-Password-2026!"
    changed = client.post(
        "/api/v1/auth/change-password",
        headers=headers,
        json={
            "current_password": temporary_password,
            "new_password": new_password,
            "confirm_password": new_password,
        },
    )
    profile_after_change = client.get("/api/v1/admin/me", headers=headers)
    db_session.refresh(user)

    assert login_response.status_code == 200
    assert login_response.json()["must_change_password"] is True
    assert blocked_dashboard.status_code == 403
    assert profile_before_change.json()["must_change_password"] is True
    assert changed.status_code == 204
    assert temporary_password not in changed.text
    assert profile_after_change.status_code == 200
    assert profile_after_change.json()["must_change_password"] is False
    assert user.password_hash != temporary_password
    assert verify_password(new_password, user.password_hash)
    assert not verify_password(temporary_password, user.password_hash)
    assert (
        client.post(
            "/api/v1/auth/login",
            json={"username": user.username, "password": new_password},
        ).status_code
        == 200
    )
    assert db_session.scalar(
        select(AuditLog).where(
            AuditLog.event_type == "auth.bootstrap_admin_password_changed"
        )
    )


def test_bootstrap_creates_existing_role_account_once_without_overwriting(
    db_session,
) -> None:
    role = Role(
        name="admingovernment",
        scope="GOVERNMENT",
        permissions=[
            Permission(
                key="dashboard.view",
                module="dashboard",
                action="view",
                label="View dashboard",
            )
        ],
    )
    db_session.add(role)
    db_session.commit()

    created = bootstrap_government_admin(
        db_session,
        password="Temporary-Initial-Password-41!",
        role_name="admingovernment",
    )
    admin = db_session.scalar(select(User).where(User.username == "daahir"))
    assert created is True
    assert admin is not None
    assert admin.is_active is True
    assert admin.must_change_password is True
    assert admin.password_hash != "Temporary-Initial-Password-41!"
    assert [assigned.name for assigned in admin.roles] == ["admingovernment"]
    assert not any(assigned.is_super_admin for assigned in admin.roles)
    initial_hash = admin.password_hash

    created_again = bootstrap_government_admin(
        db_session,
        password="Different-Temporary-Password-42!",
        role_name="admingovernment",
    )

    assert created_again is False
    assert admin.password_hash == initial_hash
    assert db_session.scalar(
        select(AuditLog).where(AuditLog.event_type == "auth.bootstrap_admin_created")
    )


def test_bootstrap_refuses_to_assign_protected_super_admin_role(db_session) -> None:
    db_session.add(
        Role(
            name="ADMIN_GOVERNMENT",
            scope="GOVERNMENT",
            is_super_admin=True,
        )
    )
    db_session.commit()

    with pytest.raises(SystemExit, match="BOOTSTRAP_GOV_ADMIN_ALLOW_SUPER_ADMIN=true"):
        bootstrap_government_admin(
            db_session,
            password="Temporary-Initial-Password-41!",
            role_name="ADMIN_GOVERNMENT",
        )

    assert db_session.scalar(select(User).where(User.username == "daahir")) is None


def test_bootstrap_assigns_super_admin_only_with_explicit_approval(db_session) -> None:
    role = Role(
        name="ADMIN_GOVERNMENT",
        scope="GOVERNMENT",
        is_super_admin=True,
    )
    db_session.add(role)
    db_session.commit()

    created = bootstrap_government_admin(
        db_session,
        password="Temporary-Initial-Password-41!",
        role_name="ADMIN_GOVERNMENT",
        allow_super_admin=True,
    )
    admin = db_session.scalar(select(User).where(User.username == "daahir"))

    assert created is True
    assert admin is not None
    assert [assigned.name for assigned in admin.roles] == ["ADMIN_GOVERNMENT"]
    assert admin.roles[0].is_super_admin is True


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
