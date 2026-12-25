import os
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker

DATABASE_URL = os.getenv("HUBIYE_TEST_DATABASE_URL")
DATABASE_NAME = make_url(DATABASE_URL).database if DATABASE_URL else None
DEDICATED_TEST_DATABASE = bool(
    DATABASE_NAME
    and any(marker in DATABASE_NAME.casefold() for marker in ("test", "qa", "integration"))
)

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(
        not DATABASE_URL or not DEDICATED_TEST_DATABASE,
        reason=(
            "Set HUBIYE_TEST_DATABASE_URL to a dedicated database whose name includes "
            "'test', 'qa', or 'integration'."
        ),
    ),
]


def test_postgresql_connection_and_latest_stage_migrations() -> None:
    assert DATABASE_URL is not None
    engine = create_engine(DATABASE_URL)
    try:
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT 1")) == 1
            tables = set(
                connection.scalars(
                    text("SELECT tablename FROM pg_tables WHERE schemaname = current_schema()")
                )
            )
            roles = set(connection.scalars(text("SELECT name FROM roles")))
    finally:
        engine.dispose()

    assert {
        "users",
        "customer_profiles",
        "product_categories",
        "manufacturers",
        "products",
        "product_batches",
        "product_serials",
        "product_prices",
        "importers",
        "product_approval_history",
        "product_scans",
        "quality_inspections",
        "security_alerts",
        "customer_reports",
        "product_recalls",
        "audit_logs",
        "regions",
        "cities",
        "roles",
        "user_roles",
        "auth_sessions",
        "refresh_tokens",
        "phone_otp_challenges",
        "email_verification_challenges",
        "customer_saved_products",
        "product_cities",
    } <= tables
    assert {"ADMIN_GOVERNMENT", "CUSTOMER"} <= roles
    assert {
        "Batch & Product Creator",
        "Product Approval Officer",
        "Batch & Product Printer",
        "Quality Inspector / Supervisor",
    } <= roles


def test_postgresql_admin_login_authorization_and_logout() -> None:
    assert DATABASE_URL is not None
    from app.config import Settings, get_settings
    from app.database import get_db
    from app.main import app
    from app.models import AuditLog, Product, Role, User
    from app.security import hash_password

    engine = create_engine(DATABASE_URL)
    test_session_factory = sessionmaker(bind=engine, expire_on_commit=False)

    def override_get_db():
        with test_session_factory() as session:
            yield session

    test_settings = Settings(
        _env_file=None,
        database_url=DATABASE_URL,
        jwt_secret_key="postgresql-integration-test-signing-key",
        app_environment="test",
    )
    original_overrides = app.dependency_overrides.copy()
    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings

    username = f"pg-admin-{uuid4().hex[:12]}"
    password = "PostgreSQL-integration-password-41"
    user_id = None
    try:
        with test_session_factory() as db:
            role = db.scalar(select(Role).where(Role.name == "ADMIN_GOVERNMENT"))
            assert role is not None
            baseline_product_count = db.scalar(select(func.count()).select_from(Product)) or 0
            user = User(username=username, password_hash=hash_password(password), roles=[role])
            db.add(user)
            db.flush()
            user_id = user.id
            db.commit()

        with TestClient(app) as client:
            login = client.post(
                "/api/v1/auth/login",
                json={"username": username, "password": password},
            )
            assert login.status_code == 200
            token = login.json()["access_token"]
            headers = {"Authorization": f"Bearer {token}"}

            profile = client.get("/api/v1/admin/me", headers=headers)
            dashboard = client.get("/api/v1/admin/dashboard", headers=headers)
            logout = client.post("/api/v1/auth/logout", headers=headers)
            revoked_profile = client.get("/api/v1/admin/me", headers=headers)

            assert profile.status_code == 200
            assert profile.json()["username"] == username
            assert dashboard.status_code == 200
            assert dashboard.json()["stats"]["total_products"] == baseline_product_count
            assert logout.status_code == 204
            assert revoked_profile.status_code == 401
    finally:
        try:
            if user_id is not None:
                with test_session_factory() as db:
                    db.execute(delete(AuditLog).where(AuditLog.actor_user_id == user_id))
                    user = db.get(User, user_id)
                    if user is not None:
                        db.delete(user)
                    db.commit()
        finally:
            app.dependency_overrides.clear()
            app.dependency_overrides.update(original_overrides)
            engine.dispose()
