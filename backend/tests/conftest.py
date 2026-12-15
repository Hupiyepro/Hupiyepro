import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+psycopg://test:test@127.0.0.1:3030/test",
)
os.environ.setdefault(
    "JWT_SECRET_KEY",
    "unit-test-bootstrap-secret-with-at-least-32-characters",
)

from app.config import Settings, get_settings
from app.database import get_db
from app.main import app
from app.models import Base


@pytest.fixture
def test_settings(tmp_path) -> Settings:
    return Settings(
        database_url="postgresql+psycopg://test:test@127.0.0.1:3030/test",
        jwt_secret_key="unit-test-signing-key-with-at-least-32-characters",
        app_environment="test",
        sms_provider="mock",
        email_otp_enabled=True,
        media_storage_dir=tmp_path / "media",
    )


@pytest.fixture
def database():
    engine = create_engine(
        "sqlite+pysqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    event.listen(
        engine,
        "connect",
        lambda connection, _: connection.execute("PRAGMA foreign_keys=ON"),
    )
    Base.metadata.create_all(engine)
    yield engine
    connection = engine.raw_connection()
    try:
        connection.driver_connection.execute("PRAGMA foreign_keys=OFF")
    finally:
        connection.close()
    Base.metadata.drop_all(engine)
    engine.dispose()


@pytest.fixture
def db_session(database) -> Session:
    session_factory = sessionmaker(bind=database, expire_on_commit=False)
    with session_factory() as session:
        yield session


@pytest.fixture
def client(database, test_settings, monkeypatch):
    session_factory = sessionmaker(bind=database, expire_on_commit=False)
    email_outbox: dict[str, list[str]] = {}

    def capture_verification_email(email: str, otp_code: str, _settings: Settings) -> None:
        email_outbox.setdefault(email, []).append(otp_code)

    monkeypatch.setattr(
        "app.api.v1.customers.send_verification_email",
        capture_verification_email,
    )

    def override_get_db():
        with session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    with TestClient(app) as test_client:
        test_client.test_email_outbox = email_outbox
        yield test_client
    app.dependency_overrides.clear()
