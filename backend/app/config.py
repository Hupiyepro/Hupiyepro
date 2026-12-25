from __future__ import annotations

import ipaddress
import socket
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import URL, make_url
from sqlalchemy.exc import ArgumentError

BACKEND_DIR = Path(__file__).resolve().parents[1]
# The checked-in development environment is the authoritative local configuration.
# Keep the optional Supabase export available for explicit deployment setup, but do
# not silently override a working local `.env` merely because the export exists.
ENV_FILE = BACKEND_DIR / ".env"
SETTINGS_CONFIG = SettingsConfigDict(
    env_file=ENV_FILE,
    env_file_encoding="utf-8",
    extra="ignore",
)


def normalize_origin(value: str) -> str | None:
    """Normalize an allowed browser origin without accepting URLs or wildcard values."""
    candidate = value.strip().rstrip("/")
    if not candidate:
        return None

    try:
        parsed = urlsplit(candidate)
        if parsed.scheme.lower() not in {"http", "https"}:
            return None
        if not parsed.hostname or parsed.username is not None or parsed.password is not None:
            return None
        if parsed.path or parsed.query or parsed.fragment:
            return None
        port = parsed.port
    except (ValueError, UnicodeError):
        return None

    scheme = parsed.scheme.lower()
    hostname = parsed.hostname.lower()
    if ":" in hostname:
        hostname = f"[{hostname}]"
    if port is not None and not ((scheme == "http" and port == 80) or (scheme == "https" and port == 443)):
        return f"{scheme}://{hostname}:{port}"
    return f"{scheme}://{hostname}"


def local_development_origins() -> list[str]:
    try:
        addresses = socket.getaddrinfo(socket.gethostname(), None, family=socket.AF_INET)
    except OSError:
        return []

    private_networks = (
        ipaddress.ip_network("10.0.0.0/8"),
        ipaddress.ip_network("172.16.0.0/12"),
        ipaddress.ip_network("192.168.0.0/16"),
    )
    origins = set()
    for address in addresses:
        try:
            ip = ipaddress.ip_address(address[4][0])
        except ValueError:
            continue
        if isinstance(ip, ipaddress.IPv4Address) and any(ip in network for network in private_networks):
            origins.add(f"http://{ip}:5173")
            origins.add(f"https://{ip}:5173")
    return sorted(origins)


class DatabaseSettings(BaseSettings):
    database_url: str = Field(repr=False)
    db_host: str | None = None
    db_port: int = Field(default=5432, gt=0, le=65535)
    db_user: str | None = None
    db_password: SecretStr | None = None
    db_name: str | None = None
    db_ssl: bool = True

    model_config = SETTINGS_CONFIG

    @model_validator(mode="before")
    @classmethod
    def build_database_url_from_parts(cls, values: Any) -> Any:
        if not isinstance(values, dict) or values.get("database_url"):
            return values

        connection_fields = ("db_host", "db_user", "db_password", "db_name")
        supplied_fields = [values.get(field) not in (None, "") for field in connection_fields]
        if any(supplied_fields) and not all(supplied_fields):
            raise ValueError(
                "Set DB_HOST, DB_USER, DB_PASSWORD, and DB_NAME together to build DATABASE_URL"
            )
        if not all(supplied_fields):
            return values

        password = values["db_password"]
        if isinstance(password, SecretStr):
            password = password.get_secret_value()
        ssl_setting = values.get("db_ssl", True)
        if isinstance(ssl_setting, str):
            ssl_setting = ssl_setting.strip().lower() in {"1", "true", "yes", "on"}
        values["database_url"] = URL.create(
            "postgresql+psycopg",
            username=values["db_user"],
            password=password,
            host=values["db_host"],
            port=values.get("db_port", 5432),
            database=values["db_name"],
            query={"sslmode": "require" if ssl_setting else "disable"},
        ).render_as_string(hide_password=False)
        return values

    @field_validator("database_url", mode="before")
    @classmethod
    def require_postgresql(cls, value: str) -> str:
        try:
            url = make_url(value)
        except (ArgumentError, TypeError) as error:
            raise ValueError("DATABASE_URL must be a valid PostgreSQL connection URL") from error

        if url.drivername in {"postgres", "postgresql"}:
            url = url.set(drivername="postgresql+psycopg")
        elif url.drivername != "postgresql+psycopg":
            raise ValueError("DATABASE_URL must use PostgreSQL with the psycopg driver")

        if "sslmode" not in url.query:
            url = url.update_query_dict({"sslmode": "require"})
        return url.render_as_string(hide_password=False)


class Settings(DatabaseSettings):
    jwt_secret_key: SecretStr = Field(min_length=32)
    bootstrap_gov_admin_password: SecretStr | None = Field(default=None, repr=False)
    bootstrap_gov_admin_role_name: str = "ADMIN_GOVERNMENT"
    bootstrap_gov_admin_allow_super_admin: bool = False
    app_environment: Literal["development", "test", "production"] = "production"
    jwt_issuer: str = "hubiye-2"
    jwt_audience: str = "hubiye-2-admin"
    refresh_token_days: int = Field(default=7, gt=0, le=30)
    access_token_minutes: int = Field(default=15, gt=0, le=60)
    cors_origins: str = (
        "http://localhost:5173,http://127.0.0.1:5173,"
        "https://hupiyepro.vercel.app"
    )
    public_verification_base_url: str = "http://localhost:5173"
    media_storage_dir: Path = Path(__file__).resolve().parents[1] / "storage"
    product_image_storage_backend: Literal["local", "s3"] = "local"
    product_image_s3_bucket: str | None = None
    product_image_s3_region: str = "us-east-1"
    product_image_s3_endpoint_url: str | None = None
    product_image_s3_access_key_id: SecretStr | None = Field(default=None, repr=False)
    product_image_s3_secret_access_key: SecretStr | None = Field(default=None, repr=False)
    sms_provider: Literal["disabled", "mock", "twilio", "textbee"] = "disabled"
    sms_enabled: bool = False
    textbee_api_key: SecretStr | None = None
    textbee_device_id: str | None = None
    textbee_base_url: str = "https://api.textbee.dev/api/v1"
    sms_default_country_code: str = "252"
    sms_max_recipients: int = Field(default=25, gt=0, le=100)
    twilio_account_sid: str | None = None
    twilio_auth_token: SecretStr | None = None
    twilio_from_number: str | None = None
    max_batch_generation_quantity: int = Field(default=1000, gt=0, le=10000)

    @model_validator(mode="after")
    def validate_sms_provider(self) -> Settings:
        if self.product_image_storage_backend == "s3" and not (
            self.product_image_s3_bucket and self.product_image_s3_bucket.strip()
        ):
            raise ValueError("PRODUCT_IMAGE_S3_BUCKET is required for S3 product image storage")
        if self.product_image_storage_backend == "s3" and not self.product_image_s3_region.strip():
            raise ValueError("PRODUCT_IMAGE_S3_REGION must not be empty")
        if self.app_environment == "production":
            if self.product_image_storage_backend != "s3":
                raise ValueError("Production requires PRODUCT_IMAGE_STORAGE_BACKEND=s3")
            access_key = (
                self.product_image_s3_access_key_id.get_secret_value().strip()
                if self.product_image_s3_access_key_id
                else ""
            )
            secret_key = (
                self.product_image_s3_secret_access_key.get_secret_value().strip()
                if self.product_image_s3_secret_access_key
                else ""
            )
            if bool(access_key) != bool(secret_key):
                raise ValueError(
                    "Configure both PRODUCT_IMAGE_S3_ACCESS_KEY_ID and "
                    "PRODUCT_IMAGE_S3_SECRET_ACCESS_KEY, or neither when using an IAM role"
                )
        if self.sms_provider == "mock" and self.app_environment == "production":
            raise ValueError("The mock SMS provider is not allowed in production")
        if self.sms_provider == "twilio" and not all(
            (self.twilio_account_sid, self.twilio_auth_token, self.twilio_from_number)
        ):
            raise ValueError("Twilio requires an account SID, auth token, and sender number")
        if (
            self.sms_enabled
            and self.sms_provider == "textbee"
            and self.app_environment == "production"
            and (not self.textbee_api_key or not self.textbee_device_id)
        ):
            raise ValueError("TextBee requires TEXTBEE_API_KEY and TEXTBEE_DEVICE_ID when SMS is enabled")
        if not self.sms_default_country_code.isdigit() or not 1 <= len(self.sms_default_country_code) <= 4:
            raise ValueError("SMS_DEFAULT_COUNTRY_CODE must contain 1 to 4 digits")
        return self

    @property
    def allowed_origins(self) -> list[str]:
        origins = []
        for origin in self.cors_origins.split(","):
            normalized = normalize_origin(origin)
            if normalized is not None:
                origins.append(normalized)
        if self.app_environment == "development":
            origins.extend(
                normalized
                for origin in local_development_origins()
                if (normalized := normalize_origin(origin)) is not None
            )
        return list(dict.fromkeys(origins))


@lru_cache
def get_settings() -> Settings:
    return Settings()


@lru_cache
def get_database_settings() -> DatabaseSettings:
    return DatabaseSettings()
