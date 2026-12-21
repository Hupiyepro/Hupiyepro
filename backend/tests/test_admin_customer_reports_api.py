from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import select

from app.models import (
    AuthSession,
    CustomerProfile,
    CustomerReport,
    Manufacturer,
    Product,
    ProductCategory,
    Role,
    User,
)
from app.security import create_access_token, hash_password


def create_user(db_session, role_name: str, *, profile: CustomerProfile | None = None) -> User:
    role = db_session.scalar(select(Role).where(Role.name == role_name))
    if role is None:
        role = Role(
            name=role_name,
            scope="CUSTOMER" if role_name == "CUSTOMER" else "GOVERNMENT",
            is_super_admin=role_name == "ADMIN_GOVERNMENT",
        )
    user = User(
        username=f"{role_name.lower()}-{uuid4().hex[:10]}",
        password_hash=hash_password("Strong-test-password-41"),
        roles=[role],
        customer_profile=profile,
    )
    db_session.add(user)
    db_session.commit()
    return user


def create_headers(db_session, user: User, test_settings) -> dict[str, str]:
    auth_session = AuthSession(
        user_id=user.id,
        expires_at=datetime.now(UTC) + timedelta(days=1),
    )
    db_session.add(auth_session)
    db_session.commit()
    token, _ = create_access_token(user.id, auth_session.id, test_settings)
    return {"Authorization": f"Bearer {token}"}


def test_admin_customer_reports_are_authorized_searchable_filtered_and_latest_first(
    client,
    db_session,
    test_settings,
) -> None:
    admin = create_user(db_session, "ADMIN_GOVERNMENT")
    admin_headers = create_headers(db_session, admin, test_settings)
    customer_profile = CustomerProfile(
        display_name="Test Report Customer",
        phone_number="+252611234567",
        email="report-customer@example.org",
    )
    customer = create_user(db_session, "CUSTOMER", profile=customer_profile)
    customer_headers = create_headers(db_session, customer, test_settings)
    category = ProductCategory(name="Report Test Category")
    manufacturer = Manufacturer(name="Report Test Manufacturer")
    db_session.add_all([category, manufacturer])
    db_session.flush()
    product = Product(
        product_code=f"REPORT-{uuid4().hex[:8]}",
        serial_number=f"REPORT-SN-{uuid4().hex[:8]}",
        name="Report test product",
        brand="Report test brand",
        category_id=category.id,
        manufacturer_id=manufacturer.id,
        country_of_origin="Somalia",
        created_by_user_id=admin.id,
    )
    db_session.add(product)
    db_session.flush()
    now = datetime.now(UTC)
    older = CustomerReport(
        product_id=product.id,
        reporter_user_id=customer.id,
        report_type="PRODUCT_QUALITY",
        description="Leaking packaging was found.",
        created_at=now - timedelta(days=2),
    )
    latest = CustomerReport(
        product_id=product.id,
        reporter_user_id=customer.id,
        report_type="COUNTERFEIT_SUSPECTED",
        description="Latest report about suspicious packaging.",
        status="IN_REVIEW",
        created_at=now,
    )
    general = CustomerReport(
        product_id=None,
        reporter_user_id=None,
        report_type="OTHER",
        description="General report without a related product or account.",
        status="RESOLVED",
        created_at=now - timedelta(days=1),
    )
    db_session.add_all([older, latest, general])
    db_session.commit()

    anonymous = client.get("/api/v1/admin/customer-reports")
    customer_access = client.get(
        "/api/v1/admin/customer-reports",
        headers=customer_headers,
    )
    first_page = client.get(
        "/api/v1/admin/customer-reports",
        headers=admin_headers,
        params={"page": 1, "page_size": 1},
    )
    second_page = client.get(
        "/api/v1/admin/customer-reports",
        headers=admin_headers,
        params={"page": 2, "page_size": 1},
    )
    searched = client.get(
        "/api/v1/admin/customer-reports",
        headers=admin_headers,
        params={"search": "leaking packaging"},
    )
    filtered = client.get(
        "/api/v1/admin/customer-reports",
        headers=admin_headers,
        params={"status": "RESOLVED", "report_type": "OTHER"},
    )
    invalid_pagination = client.get(
        "/api/v1/admin/customer-reports",
        headers=admin_headers,
        params={"page_size": 101},
    )

    assert anonymous.status_code == 401
    assert customer_access.status_code == 403
    assert first_page.status_code == 200
    assert first_page.json()["total"] == 3
    assert first_page.json()["items"][0]["id"] == str(latest.id)
    assert first_page.json()["items"][0]["product_name"] == product.name
    assert first_page.json()["items"][0]["customer_name"] == customer_profile.display_name
    assert first_page.json()["items"][0]["customer_phone"] == customer_profile.phone_number
    assert second_page.json()["items"][0]["id"] == str(general.id)
    assert second_page.json()["items"][0]["product_name"] is None
    assert second_page.json()["items"][0]["customer_phone"] is None
    assert searched.json()["total"] == 1
    assert searched.json()["items"][0]["id"] == str(older.id)
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["id"] == str(general.id)
    assert invalid_pagination.status_code == 422
