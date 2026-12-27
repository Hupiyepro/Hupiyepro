from __future__ import annotations

from urllib.parse import urlsplit

MAX_PRODUCT_IMAGE_URL_LENGTH = 2048
_SUPPORTED_EXTENSIONS = frozenset({"jpg", "jpeg", "png", "webp", "avif"})


def validate_product_image_url(value: object) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        raise ValueError("Image URLs must be strings")  # noqa: TRY004
    if not value or len(value) > MAX_PRODUCT_IMAGE_URL_LENGTH:
        raise ValueError("Image URL must be between 1 and 2048 characters")
    if any(character.isspace() or ord(character) < 32 for character in value):
        raise ValueError("Image URL cannot contain whitespace or control characters")
    if "\\" in value:
        raise ValueError("Image URL cannot contain backslashes")

    try:
        parsed = urlsplit(value)
        port = parsed.port
    except ValueError as error:
        raise ValueError("Image URL is invalid") from error

    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise ValueError("Image URL must use HTTPS")
    if parsed.username is not None or parsed.password is not None:
        raise ValueError("Image URL cannot contain embedded credentials")
    if parsed.fragment:
        raise ValueError("Image URL cannot contain a fragment")
    if port == 0:
        raise ValueError("Image URL port must be greater than zero")
    extension = parsed.path.rsplit("/", 1)[-1].rsplit(".", 1)[-1].lower()
    if extension not in _SUPPORTED_EXTENSIONS:
        raise ValueError("Image URL must end in JPG, JPEG, PNG, WEBP, or AVIF")
    return value
