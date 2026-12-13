from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import select

from app.models import AuditLog, CustomerProfile, Role, User
from app.security import hash_password

ADMIN_PASSWORD = "Strong-government-password-41"


def add_admin(db_session, username: str = "government-admin") -> User:
    role = db_session.scalar(select(Role).where(Role.name == "ADMIN_GOVERNMENT"))
    if role is None:
        role = Role(name="ADMIN_GOVERNMENT")
    user = User(
        username=username,
        password_hash=hash_password(ADMIN_PASSWORD),
        is_active=True,
        roles=[role],
    )
    db_session.add(user)
    db_session.commit()
    return user


def admin_headers(client, admin: User) -> dict[str, str]:
    login = client.post(
        "/api/v1/auth/login",
        json={"username": admin.username, "password": ADMIN_PASSWORD},
    )
    assert login.status_code == 200
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


def add_customer(db_session) -> User:
    role = db_session.scalar(select(Role).where(Role.name == "CUSTOMER"))
    if role is None:
        role = Role(name="CUSTOMER")
    user = User(
        username=f"customer-{uuid4().hex[:8]}",
        password_hash=hash_password("Strong-customer-password-41"),
        is_active=True,
        roles=[role],
        customer_profile=CustomerProfile(
            display_name="Test Registered Customer",
            phone_number="+252611234567",
            email=f"customer-{uuid4().hex[:8]}@example.org",
            email_verified_at=datetime.now(UTC),
            phone_verified_at=datetime.now(UTC),
        ),
    )
    db_session.add(user)
    db_session.commit()
    return user


def test_admin_customer_directory_and_details_do_not_expose_passwords(
    client,
    db_session,
) -> None:
    admin = add_admin(db_session)
    customer = add_customer(db_session)
    headers = admin_headers(client, admin)

    listed = client.get(
        "/api/v1/admin/users/customers",
        headers=headers,
        params={"search": "Test Registered", "page": 1, "page_size": 25},
    )
    detail = client.get(
        f"/api/v1/admin/users/customers/{customer.id}",
        headers=headers,
    )

    assert listed.status_code == 200
    assert listed.json()["total"] == 1
    item = listed.json()["items"][0]
    assert item["full_name"] == "Test Registered Customer"
    assert item["phone_number"] == customer.customer_profile.phone_number
    assert "password" not in item
    assert "password_hash" not in item
    assert "refresh_token" not in item
    assert detail.status_code == 200
    assert detail.json()["phone_number"] == customer.customer_profile.phone_number
    assert "password" not in detail.json()


def test_admin_roles_user_status_and_role_updates_are_audited(
    client,
    db_session,
) -> None:
    admin = add_admin(db_session)
    customer = add_customer(db_session)
    headers = admin_headers(client, admin)

    roles = client.get("/api/v1/admin/roles", headers=headers)
    users = client.get("/api/v1/admin/users", headers=headers)
    suspend = client.patch(
        f"/api/v1/admin/users/{customer.id}/status",
        headers=headers,
        json={"is_active": False},
    )
    reactivate = client.patch(
        f"/api/v1/admin/users/{customer.id}/status",
        headers=headers,
        json={"is_active": True},
    )
    update_role = client.patch(
        f"/api/v1/admin/users/{customer.id}/roles",
        headers=headers,
        json={"role_names": ["CUSTOMER"]},
    )

    assert roles.status_code == 200
    assert {role["name"] for role in roles.json()} == {"ADMIN_GOVERNMENT", "CUSTOMER"}
    assert all({"description", "scope", "permissions"} <= role.keys() for role in roles.json())
    assert all(role["scope"] in {"GOVERNMENT", "CUSTOMER"} for role in roles.json())
    assert all(role["permissions"] for role in roles.json())
    assert users.status_code == 200
    assert users.json()["total"] >= 2
    assert suspend.status_code == 200
    assert suspend.json()["account_status"] == "SUSPENDED"
    assert reactivate.status_code == 200
    assert reactivate.json()["account_status"] == "ACTIVE"
    assert update_role.status_code == 200
    assert update_role.json()["roles"] == ["CUSTOMER"]
    assert db_session.scalar(
        select(AuditLog).where(AuditLog.event_type == "admin.user.status_updated")
    )
    assert db_session.scalar(
        select(AuditLog).where(AuditLog.event_type == "admin.user.roles_updated")
    )


def test_admin_cannot_suspend_super_admin_or_remove_own_role(
    client,
    db_session,
) -> None:
    admin = add_admin(db_session)
    headers = admin_headers(client, admin)

    suspend_super = client.patch(
        f"/api/v1/admin/users/{admin.id}/status",
        headers=headers,
        json={"is_active": False},
    )
    remove_super_role = client.patch(
        f"/api/v1/admin/users/{admin.id}/roles",
        headers=headers,
        json={"role_names": ["CUSTOMER"]},
    )

    assert suspend_super.status_code == 403
    assert remove_super_role.status_code == 403


def test_admin_can_create_government_staff_without_public_role_escalation(
    client,
    db_session,
) -> None:
    admin = add_admin(db_session)
    headers = admin_headers(client, admin)

    created = client.post(
        "/api/v1/admin/users/government-staff",
        headers=headers,
        json={
            "username": f"staff-{uuid4().hex[:8]}",
            "password": "Government-staff-password-52",
            "role_name": "ADMIN_GOVERNMENT",
        },
    )
    duplicate = client.post(
        "/api/v1/admin/users/government-staff",
        headers=headers,
        json={
            "username": created.json()["username"],
            "password": "Government-staff-password-52",
            "role_name": "ADMIN_GOVERNMENT",
        },
    )

    assert created.status_code == 200
    assert created.json()["roles"] == ["ADMIN_GOVERNMENT"]
    assert duplicate.status_code == 409
    staff = db_session.scalar(
        select(User).where(User.username == created.json()["username"])
    )
    assert staff is not None
    assert {role.name for role in staff.roles} == {"ADMIN_GOVERNMENT"}


def test_customer_cannot_access_admin_user_management(client, db_session) -> None:
    customer = add_customer(db_session)
    login = client.post(
        "/api/v1/auth/customer/login",
        json={
            "phone_number": customer.customer_profile.phone_number,
            "password": "Strong-customer-password-41",
        },
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    customers = client.get("/api/v1/admin/users/customers", headers=headers)
    roles = client.get("/api/v1/admin/roles", headers=headers)

    assert login.status_code == 200
    assert customers.status_code == 403
    assert roles.status_code == 403
