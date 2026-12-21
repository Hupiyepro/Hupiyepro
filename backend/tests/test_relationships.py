from datetime import UTC, datetime, timedelta
from uuid import uuid4

import pytest
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import joinedload, selectinload

from app.models import (
    AuditLog,
    AuthSession,
    City,
    CustomerProfile,
    CustomerReport,
    CustomerSavedProduct,
    Importer,
    Manufacturer,
    Product,
    ProductApprovalHistory,
    ProductBatch,
    ProductCategory,
    ProductPrice,
    ProductQrCode,
    ProductRecall,
    ProductScan,
    ProductSerial,
    QualityInspection,
    RefreshToken,
    Region,
    Role,
    User,
)
from app.security import hash_password


def test_catalogue_and_identity_relationships_join_and_eager_load(db_session) -> None:
    admin_role = Role(name="ADMIN_GOVERNMENT", is_super_admin=True)
    customer_role = Role(name="CUSTOMER", scope="CUSTOMER")
    admin = User(
        username="relationship-admin",
        password_hash=hash_password("Relationship-test-password-41"),
        roles=[admin_role],
    )
    customer = User(
        username="relationship-customer",
        password_hash=hash_password("Relationship-test-password-42"),
        roles=[customer_role],
    )
    region = Region(name="Relationship Region")
    category = ProductCategory(name="Relationship Category")
    subcategory = ProductCategory(name="Relationship Subcategory", parent=category)
    manufacturer = Manufacturer(name="Relationship Manufacturer", country="Somalia")
    importer = Importer(name="Relationship Importer", country="Somalia")
    db_session.add_all(
        [admin, customer, region, category, subcategory, manufacturer, importer]
    )
    db_session.flush()

    city = City(name="Relationship City", region=region)
    db_session.add(city)
    db_session.flush()
    profile = CustomerProfile(
        display_name="Relationship Customer",
        phone_number="+252610000001",
        email="relationship@example.test",
        city_id=city.id,
    )
    customer.customer_profile = profile
    auth_session = AuthSession(user=customer, expires_at=datetime.now(UTC) + timedelta(days=1))
    auth_session.refresh_tokens.append(
        RefreshToken(
            token_hash=uuid4().hex + uuid4().hex,
            expires_at=auth_session.expires_at,
        )
    )
    product = Product(
        name="Relationship Product",
        product_code=f"REL-{uuid4().hex}",
        serial_number=f"REL-{uuid4().hex}",
        brand="Relationship Brand",
        category=category,
        manufacturer=manufacturer,
        importer=importer,
        created_by_user_id=admin.id,
        approval_status="DRAFT",
    )
    product.available_cities.append(city)
    batch = ProductBatch(
        product=product,
        batch_code=f"REL-BATCH-{uuid4().hex}",
        quantity=1,
        quality_status="PASSED",
        inspection_status="PASSED",
    )
    serial = ProductSerial(
        batch=batch,
        serial_number=f"REL-PKG-{uuid4().hex}",
        qr_token_hash=uuid4().hex + uuid4().hex,
    )
    qr_code = ProductQrCode(
        product=product,
        token_hash=uuid4().hex + uuid4().hex,
        image_path="relationship-qr.png",
    )
    approval = ProductApprovalHistory(
        product=product,
        actor_user_id=admin.id,
        action="CREATE",
        previous_status="",
        new_status="DRAFT",
    )
    price = ProductPrice(
        product=product,
        official_mrp=12.50,
        currency="SOS",
        effective_from=datetime.now(UTC),
        set_by_user_id=admin.id,
    )
    db_session.add_all(
        [
            product,
            batch,
            serial,
            qr_code,
            approval,
            price,
            auth_session,
        ]
    )
    db_session.flush()

    inspection = QualityInspection(
        product_id=product.id,
        batch=batch,
        inspector_user_id=admin.id,
        result="PASS",
    )
    scan = ProductScan(
        product_serial=serial,
        product_id=product.id,
        batch_id=batch.id,
        scanned_by_user_id=customer.id,
        scan_type="CUSTOMER_QR_SCAN",
        result="INVALID_QR",
    )
    recall = ProductRecall(
        product_id=product.id,
        reason="Relationship test record",
        announced_by_user_id=admin.id,
    )
    report = CustomerReport(
        product_id=product.id,
        reporter_user_id=customer.id,
        report_type="QUALITY",
        description="Relationship test record",
    )
    saved_product = CustomerSavedProduct(user_id=customer.id, product_id=product.id)
    audit_log = AuditLog(
        actor=admin,
        event_type="relationship.test",
        resource_type="product",
        resource_id=str(product.id),
    )
    db_session.add_all(
        [
            inspection,
            scan,
            recall,
            report,
            saved_product,
            audit_log,
        ]
    )
    db_session.commit()
    db_session.expire_all()

    loaded_product = db_session.scalar(
        select(Product)
        .options(
            joinedload(Product.category),
            joinedload(Product.manufacturer),
            joinedload(Product.importer),
            joinedload(Product.qr_code),
            selectinload(Product.batches).selectinload(ProductBatch.serials),
            selectinload(Product.prices),
            selectinload(Product.approval_history),
            selectinload(Product.available_cities),
        )
        .where(Product.id == product.id)
    )
    assert loaded_product is not None
    assert loaded_product.category.products[0].id == product.id
    assert loaded_product.category.children[0].id == subcategory.id
    assert loaded_product.manufacturer.products[0].id == product.id
    assert loaded_product.importer.products[0].id == product.id
    assert loaded_product.batches[0].product.id == product.id
    assert loaded_product.serials[0].id == serial.id
    assert loaded_product.serials[0].product.id == product.id
    assert loaded_product.qr_code.id == qr_code.id
    assert loaded_product.prices[0].id == price.id
    assert loaded_product.approval_history[0].id == approval.id
    assert loaded_product.available_cities[0].id == city.id
    assert loaded_product.batches[0].quality_inspections[0].id == inspection.id
    assert loaded_product.serials[0].scans[0].id == scan.id

    loaded_customer = db_session.scalar(
        select(User)
        .options(joinedload(User.customer_profile), selectinload(User.auth_sessions))
        .where(User.id == customer.id)
    )
    assert loaded_customer is not None
    assert loaded_customer.roles[0].name == "CUSTOMER"
    assert loaded_customer.customer_profile.city_id == city.id
    assert loaded_customer.auth_sessions[0].refresh_tokens[0].id is not None
    assert db_session.scalar(select(AuditLog).where(AuditLog.id == audit_log.id)).actor.id == admin.id
    city_region = db_session.execute(
        select(City.name, Region.name)
        .join(Region, Region.id == City.region_id)
        .where(City.id == loaded_customer.customer_profile.city_id)
    ).one()
    assert city_region == ("Relationship City", "Relationship Region")
    assert db_session.get(CustomerSavedProduct, saved_product.id) is not None

    joined_scan = db_session.execute(
        select(Product.name, User.username)
        .select_from(ProductScan)
        .join(Product, Product.id == ProductScan.product_id)
        .join(User, User.id == ProductScan.scanned_by_user_id)
        .where(ProductScan.id == scan.id)
    ).one()
    assert joined_scan == ("Relationship Product", "relationship-customer")
    joined_report = db_session.execute(
        select(Product.name, User.username)
        .select_from(CustomerReport)
        .join(Product, Product.id == CustomerReport.product_id)
        .join(User, User.id == CustomerReport.reporter_user_id)
        .where(CustomerReport.id == report.id)
    ).one()
    assert joined_report == ("Relationship Product", "relationship-customer")
    joined_recall = db_session.execute(
        select(Product.name, ProductRecall.reason)
        .select_from(ProductRecall)
        .join(Product, Product.id == ProductRecall.product_id)
        .where(ProductRecall.id == recall.id)
    ).one()
    assert joined_recall == ("Relationship Product", "Relationship test record")


def test_test_database_enforces_foreign_keys_and_rolls_back_invalid_product(db_session) -> None:
    invalid_product = Product(
        name="Invalid relationship product",
        product_code=f"INVALID-{uuid4().hex}",
        serial_number=f"INVALID-{uuid4().hex}",
        category_id=uuid4(),
        manufacturer_id=uuid4(),
        created_by_user_id=uuid4(),
    )
    db_session.add(invalid_product)

    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()

    assert db_session.scalar(select(func.count()).select_from(Product)) == 0
