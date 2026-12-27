import pytest
from pydantic import ValidationError

from app.config import Settings
from app.image_urls import validate_product_image_url
from app.schemas import ProductCreate, ProductUpdate

AVIF_URL = (
    "https://user86394.na.imgto.link/public/20261227/"
    "c92eaac611dd7bbf738e1dd4-bariis-sample.avif"
)


@pytest.mark.parametrize(
    "url",
    [
        AVIF_URL,
        "https://images.example.test/product.jpg",
        "https://images.example.test/product.jpeg?version=3",
        "https://images.example.test/product.png",
        "https://images.example.test/product.webp",
    ],
)
def test_product_image_url_validation_accepts_supported_https_urls_exactly(url: str) -> None:
    assert validate_product_image_url(url) == url
    payload = ProductCreate.model_validate(
        {
            "name": "Test",
            "brand": "Test",
            "category_id": "00000000-0000-0000-0000-000000000001",
            "manufacturer_id": "00000000-0000-0000-0000-000000000002",
            "country_of_origin": "Test",
            "primary_image_url": url,
        }
    )
    assert payload.primary_image_url == url


@pytest.mark.parametrize(
    "url",
    [
        "javascript:alert(1)",
        "file:///tmp/product.jpg",
        "http://images.example.test/product.jpg",
        "//images.example.test/product.jpg",
        "https://user:password@images.example.test/product.jpg",
        "https://images.example.test/product.gif",
        "https://images.example.test/product.jpg#fragment",
        "https://images.example.test/product.jpg ",
    ],
)
def test_product_image_url_validation_rejects_unsafe_or_unsupported_urls(url: str) -> None:
    with pytest.raises(ValueError):
        validate_product_image_url(url)


def test_product_update_validates_and_preserves_external_image_urls() -> None:
    payload = ProductUpdate.model_validate(
        {
            "primary_image_url": AVIF_URL,
            "secondary_image_url": "https://images.example.test/detail.webp",
        }
    )

    assert payload.primary_image_url == AVIF_URL
    assert payload.model_dump(exclude_unset=True)["primary_image_url"] == AVIF_URL

    with pytest.raises(ValidationError):
        ProductUpdate(primary_image_url="javascript:alert(1)")


def test_production_external_product_url_needs_no_media_directory_setting() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://user:password@localhost:5432/hubiye",
        jwt_secret_key="configuration-test-secret-value-at-least-32",
        app_environment="production",
    )
    payload = ProductCreate.model_validate(
        {
            "name": "External image product",
            "brand": "Test brand",
            "category_id": "00000000-0000-0000-0000-000000000001",
            "manufacturer_id": "00000000-0000-0000-0000-000000000002",
            "country_of_origin": "Test country",
            "primary_image_url": AVIF_URL,
        }
    )

    assert "media_storage_dir" not in settings.model_fields_set
    assert payload.primary_image_url == AVIF_URL
