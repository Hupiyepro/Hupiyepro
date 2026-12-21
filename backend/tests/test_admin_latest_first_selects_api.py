from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import select

from app.models import (
    AuthSession,
    City,
    CustomerProfile,
    Importer,
    Manufacturer,
    Product,
    ProductBatch,
    ProductCategory,
    ProductSerial,
    Region,
    Role,
    User,
)
from app.security import create_access_token, hash_password


def create_admin_headers(client, db_session, test_settings) -> tuple[User, dict[str, str]]:
    role = db_session.scalar(select(Role).where(Role.name == "ADMIN_GOVERNMENT"))
    if role is None:
        role = Role(name="ADMIN_GOVERNMENT", is_super_admin=True)
    admin = User(
        username=f"select-admin-{uuid4().hex[:8]}",
        password_hash=hash_password("Strong-select-admin-password-41"),
        roles=[role],
    )
    db_session.add(admin)
    db_session.flush()
    auth_session = AuthSession(
        user_id=admin.id,
        expires_at=datetime.now(UTC) + timedelta(days=1),
    )
    db_session.add(auth_session)
    db_session.commit()
    token, _ = create_access_token(admin.id, auth_session.id, test_settings)
    return admin, {"Authorization": f"Bearer {token}"}


def test_reference_and_location_lists_are_latest_first(
    client,
    db_session,
    test_settings,
) -> None:
    _, headers = create_admin_headers(client, db_session, test_settings)
    now = datetime.now(UTC)
    old = now - timedelta(days=2)
    newer = now - timedelta(days=1)
    categories = [
        ProductCategory(name="Older select category", created_at=old),
        ProductCategory(name="Newest select category", created_at=now),
    ]
    manufacturers = [
        Manufacturer(name="Older select manufacturer", created_at=old),
        Manufacturer(name="Newest select manufacturer", created_at=now),
    ]
    importers = [
        Importer(name="Older select importer", created_at=old),
        Importer(name="Newest select importer", created_at=now),
    ]
    old_region = Region(name="Older select region", created_at=old)
    new_region = Region(name="Newest select region", created_at=now)
    old_city = City(name="Older city", region=old_region, created_at=old)
    newer_city = City(name="Newest city", region=new_region, created_at=now)
    older_city_in_new_region = City(name="Older city in newest region", region=new_region, created_at=newer)
    db_session.add_all([
        *categories,
        *manufacturers,
        *importers,
        old_city,
        newer_city,
        older_city_in_new_region,
    ])
    db_session.commit()

    category_list = client.get("/api/v1/admin/products/categories", headers=headers)
    manufacturer_list = client.get("/api/v1/admin/products/manufacturers", headers=headers)
    importer_list = client.get("/api/v1/admin/products/importers", headers=headers)
    locations = client.get("/api/v1/admin/locations", headers=headers)

    assert category_list.status_code == 200
    assert [item["name"] for item in category_list.json()] == [
        "Newest select category",
        "Older select category",
    ]
    assert [item["name"] for item in manufacturer_list.json()] == [
        "Newest select manufacturer",
        "Older select manufacturer",
    ]
    assert [item["name"] for item in importer_list.json()] == [
        "Newest select importer",
        "Older select importer",
    ]
    assert [item["name"] for item in locations.json()["regions"]] == [
        "Newest select region",
        "Older select region",
    ]
    newest_region = locations.json()["regions"][0]
    assert [item["name"] for item in newest_region["cities"]] == [
        "Newest city",
        "Older city in newest region",
    ]


def test_products_batches_and_serials_are_latest_first(
    client,
    db_session,
    test_settings,
) -> None:
    admin, headers = create_admin_headers(client, db_session, test_settings)
    category = ProductCategory(name="Latest first product category")
    manufacturer = Manufacturer(name="Latest first product manufacturer")
    db_session.add_all([category, manufacturer])
    db_session.flush()
    now = datetime.now(UTC)
    older_product = Product(
        product_code=f"SEL-{uuid4().hex[:8]}",
        serial_number=f"SEL-SN-{uuid4().hex[:8]}",
        name="Older select product",
        brand="Select test",
        category_id=category.id,
        manufacturer_id=manufacturer.id,
        country_of_origin="Somalia",
        created_by_user_id=admin.id,
        created_at=now - timedelta(days=2),
    )
    newest_product = Product(
        product_code=f"SEL-{uuid4().hex[:8]}",
        serial_number=f"SEL-SN-{uuid4().hex[:8]}",
        name="Newest select product",
        brand="Select test",
        category_id=category.id,
        manufacturer_id=manufacturer.id,
        country_of_origin="Somalia",
        created_by_user_id=admin.id,
        created_at=now,
    )
    db_session.add_all([older_product, newest_product])
    db_session.flush()
    older_batch = ProductBatch(
        product_id=newest_product.id,
        batch_code="OLDER-BATCH",
        quantity=1,
        created_at=now - timedelta(days=2),
    )
    newest_batch = ProductBatch(
        product_id=newest_product.id,
        batch_code="NEWEST-BATCH",
        quantity=1,
        created_at=now,
    )
    db_session.add_all([older_batch, newest_batch])
    db_session.flush()
    older_serial = ProductSerial(
        batch_id=older_batch.id,
        serial_number=f"OLDER-{uuid4().hex[:8]}",
        created_at=now - timedelta(days=2),
    )
    newest_serial = ProductSerial(
        batch_id=newest_batch.id,
        serial_number=f"NEWEST-{uuid4().hex[:8]}",
        created_at=now,
    )
    db_session.add_all([older_serial, newest_serial])
    db_session.commit()

    products = client.get("/api/v1/admin/products?page_size=10", headers=headers)
    batches = client.get("/api/v1/admin/products/batches", headers=headers)
    serials = client.get("/api/v1/admin/serials?page_size=10", headers=headers)

    assert products.status_code == 200
    assert products.json()["items"][0]["id"] == str(newest_product.id)
    assert batches.status_code == 200
    assert [item["batch_code"] for item in batches.json()] == [
        "NEWEST-BATCH",
        "OLDER-BATCH",
    ]
    assert serials.status_code == 200
    assert [item["serial_number"] for item in serials.json()] == [
        newest_serial.serial_number,
        older_serial.serial_number,
    ]


def test_customer_and_government_officer_lists_are_latest_first(
    client,
    db_session,
    test_settings,
) -> None:
    admin, headers = create_admin_headers(client, db_session, test_settings)
    now = datetime.now(UTC)
    admin.created_at = now - timedelta(days=10)
    customer_role = db_session.scalar(select(Role).where(Role.name == "CUSTOMER"))
    if customer_role is None:
        customer_role = Role(name="CUSTOMER", scope="CUSTOMER")
    older_customer = User(
        username=f"older-customer-{uuid4().hex[:8]}",
        password_hash=hash_password("Strong-select-customer-password-41"),
        roles=[customer_role],
        customer_profile=CustomerProfile(
            display_name="Older customer",
            phone_number=f"+25261{uuid4().int % 10**7:07d}",
            email=f"older-{uuid4().hex[:8]}@example.org",
            created_at=now - timedelta(days=2),
        ),
    )
    newest_customer = User(
        username=f"newest-customer-{uuid4().hex[:8]}",
        password_hash=hash_password("Strong-select-customer-password-41"),
        roles=[customer_role],
        customer_profile=CustomerProfile(
            display_name="Newest customer",
            phone_number=f"+25261{uuid4().int % 10**7:07d}",
            email=f"newest-{uuid4().hex[:8]}@example.org",
            created_at=now,
        ),
    )
    older_officer = User(
        username=f"older-officer-{uuid4().hex[:8]}",
        password_hash=hash_password("Strong-select-officer-password-41"),
        roles=[admin.roles[0]],
        created_at=now - timedelta(days=2),
    )
    newest_officer = User(
        username=f"newest-officer-{uuid4().hex[:8]}",
        password_hash=hash_password("Strong-select-officer-password-41"),
        roles=[admin.roles[0]],
        created_at=now,
    )
    db_session.add_all([
        older_customer,
        newest_customer,
        older_officer,
        newest_officer,
    ])
    db_session.commit()

    customers = client.get("/api/v1/admin/users/customers", headers=headers)
    officers = client.get("/api/v1/admin/officers", headers=headers)

    assert customers.status_code == 200
    assert customers.json()["items"][0]["full_name"] == "Newest customer"
    assert customers.json()["items"][1]["full_name"] == "Older customer"
    assert officers.status_code == 200
    assert officers.json()[0]["username"] == newest_officer.username
    assert officers.json()[1]["username"] == older_officer.username
