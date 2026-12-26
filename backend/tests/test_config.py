import socket
from pathlib import Path

import pytest
from sqlalchemy.engine import make_url

from app.config import DatabaseSettings, Settings, normalize_origin


def test_origin_normalization_and_multiple_origins(monkeypatch) -> None:
    monkeypatch.setattr("app.config.is_mounted_path", lambda _path: True)
    monkeypatch.setattr("app.config.is_writable_path", lambda _path: True)
    settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://user:password@localhost:5432/hubiye",
        jwt_secret_key="configuration-test-secret-value-at-least-32",
        app_environment="production",
        product_image_storage_backend="local",
        media_storage_dir=Path("/var/data"),
        cors_origins=(
            " https://hupiyepro.vercel.app/ , "
            "http://localhost:5173, https://example.com/"
        ),
    )

    assert settings.allowed_origins == [
        "https://hupiyepro.vercel.app",
        "http://localhost:5173",
        "https://example.com",
    ]
    assert normalize_origin("HTTPS://Example.COM:443/") == "https://example.com"
    assert normalize_origin("*") is None
    assert normalize_origin("https://example.com/some/path") is None


def test_neon_style_database_url_uses_psycopg_and_requires_tls() -> None:
    settings = DatabaseSettings(
        _env_file=None,
        database_url="postgresql://user:password@ep-example.neon.tech:5432/hubiye",
    )

    url = make_url(settings.database_url)

    assert url.drivername == "postgresql+psycopg"
    assert url.query["sslmode"] == "require"


def test_database_settings_do_not_require_jwt_secret() -> None:
    settings = DatabaseSettings(
        _env_file=None,
        database_url="postgresql://user:password@localhost:5432/hubiye?sslmode=disable",
    )

    assert settings.database_url.startswith("postgresql+psycopg://")


def test_settings_builds_safe_postgresql_url_from_db_fields() -> None:
    password = "p@ss:/word"
    settings = Settings(
        _env_file=None,
        database_url="",
        db_host="localhost",
        db_port=3030,
        db_user="test-user",
        db_password=password,
        db_name="Hubiye2",
        db_ssl=False,
        jwt_secret_key="configuration-test-secret-value-at-least-32",
        app_environment="test",
    )

    url = make_url(settings.database_url)

    assert url.drivername == "postgresql+psycopg"
    assert url.username == "test-user"
    assert url.password == password
    assert url.host == "localhost"
    assert url.port == 3030
    assert url.database == "Hubiye2"
    assert url.query["sslmode"] == "disable"
    assert password not in repr(settings)


def test_development_cors_includes_detected_private_lan_addresses(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.config.socket.getaddrinfo",
        lambda *_args, **_kwargs: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.0.246", 0)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("172.20.2.10", 0)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("203.0.113.8", 0)),
        ],
    )
    settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://user:password@localhost:5432/hubiye",
        jwt_secret_key="configuration-test-secret-value-at-least-32",
        app_environment="development",
        cors_origins="http://localhost:5173",
    )

    assert "http://192.168.0.246:5173" in settings.allowed_origins
    assert "https://192.168.0.246:5173" in settings.allowed_origins
    assert "http://172.20.2.10:5173" in settings.allowed_origins
    assert "http://203.0.113.8:5173" not in settings.allowed_origins


def test_non_development_cors_does_not_add_lan_addresses(monkeypatch) -> None:
    monkeypatch.setattr(
        "app.config.socket.getaddrinfo",
        lambda *_args, **_kwargs: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("192.168.0.246", 0)),
        ],
    )
    monkeypatch.setattr("app.config.is_mounted_path", lambda _path: True)
    monkeypatch.setattr("app.config.is_writable_path", lambda _path: True)
    settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://user:password@localhost:5432/hubiye",
        jwt_secret_key="configuration-test-secret-value-at-least-32",
        app_environment="production",
        product_image_storage_backend="local",
        media_storage_dir=Path("/var/data"),
        cors_origins="https://hubiye.example",
    )

    assert settings.allowed_origins == ["https://hubiye.example"]


def test_production_requires_explicit_media_backend() -> None:
    with pytest.raises(ValueError, match="PRODUCT_IMAGE_STORAGE_BACKEND=local"):
        Settings(
            _env_file=None,
            database_url="postgresql+psycopg://user:password@localhost:5432/hubiye",
            jwt_secret_key="configuration-test-secret-value-at-least-32",
            app_environment="production",
            media_storage_dir=Path("/var/data"),
        )


def test_production_requires_explicit_persistent_media_directory() -> None:
    with pytest.raises(ValueError, match="MEDIA_STORAGE_DIR explicitly"):
        Settings(
            _env_file=None,
            database_url="postgresql+psycopg://user:password@localhost:5432/hubiye",
            jwt_secret_key="configuration-test-secret-value-at-least-32",
            app_environment="production",
            product_image_storage_backend="local",
        )


def test_production_rejects_non_render_disk_path(monkeypatch, tmp_path) -> None:
    monkeypatch.setattr("app.config.is_mounted_path", lambda _path: True)
    monkeypatch.setattr("app.config.is_writable_path", lambda _path: True)
    with pytest.raises(ValueError, match="MEDIA_STORAGE_DIR=/var/data"):
        Settings(
            _env_file=None,
            database_url="postgresql+psycopg://user:password@localhost:5432/hubiye",
            jwt_secret_key="configuration-test-secret-value-at-least-32",
            app_environment="production",
            product_image_storage_backend="local",
            media_storage_dir=tmp_path,
        )


def test_production_rejects_unmounted_disk(monkeypatch) -> None:
    monkeypatch.setattr("app.config.is_mounted_path", lambda _path: False)
    with pytest.raises(ValueError, match="not a mounted Render Persistent Disk"):
        Settings(
            _env_file=None,
            database_url="postgresql+psycopg://user:password@localhost:5432/hubiye",
            jwt_secret_key="configuration-test-secret-value-at-least-32",
            app_environment="production",
            product_image_storage_backend="local",
            media_storage_dir=Path("/var/data"),
        )


def test_production_rejects_unwritable_disk(monkeypatch) -> None:
    monkeypatch.setattr("app.config.is_mounted_path", lambda _path: True)
    monkeypatch.setattr("app.config.is_writable_path", lambda _path: False)
    with pytest.raises(ValueError, match="must be writable"):
        Settings(
            _env_file=None,
            database_url="postgresql+psycopg://user:password@localhost:5432/hubiye",
            jwt_secret_key="configuration-test-secret-value-at-least-32",
            app_environment="production",
            product_image_storage_backend="local",
            media_storage_dir=Path("/var/data"),
        )


def test_production_accepts_mocked_mounted_and_writable_disk(monkeypatch) -> None:
    monkeypatch.setattr("app.config.is_mounted_path", lambda _path: True)
    monkeypatch.setattr("app.config.is_writable_path", lambda _path: True)
    settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://user:password@localhost:5432/hubiye",
        jwt_secret_key="configuration-test-secret-value-at-least-32",
        app_environment="production",
        product_image_storage_backend="local",
        media_storage_dir=Path("/var/data"),
    )

    assert settings.media_storage_dir == Path("/var/data")
