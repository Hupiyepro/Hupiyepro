from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status
from PIL import Image, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.media_storage import (
    LocalMediaStorage,
    StoredMedia,
    validate_media_key,
)
from app.models import Product, RegistrationBatchSample

MAX_IMAGE_SIZE = 5 * 1024 * 1024
MAX_IMAGE_DIMENSION = 6000
ALLOWED_FORMATS = {
    "JPEG": ("JPEG", ".jpg", {"image/jpeg"}, {".jpg", ".jpeg"}),
    "PNG": ("PNG", ".png", {"image/png"}, {".png"}),
    "WEBP": ("WEBP", ".webp", {"image/webp"}, {".webp"}),
}
@dataclass(frozen=True)
class StoredProductImage:
    content: bytes
    content_type: str


def _validate_image_key(image_key: str) -> str:
    return validate_media_key(image_key)


def _media_storage(settings: Settings) -> LocalMediaStorage:
    return LocalMediaStorage(settings.media_storage_dir)


def read_media(media_key: str, settings: Settings) -> StoredMedia | None:
    return _media_storage(settings).read(media_key)


def media_exists(media_key: str, settings: Settings) -> bool:
    return _media_storage(settings).exists(media_key)


def delete_media(media_key: str, settings: Settings) -> None:
    _media_storage(settings).delete(media_key)


def delete_product_image(image_key: str, settings: Settings) -> None:
    key = _validate_image_key(image_key)
    delete_media(key, settings)


def read_product_image(image_key: str, settings: Settings) -> StoredProductImage | None:
    key = _validate_image_key(image_key)
    media = read_media(key, settings)
    if media is None:
        return None
    return StoredProductImage(media.content, media.content_type)


def product_image_exists(image_key: str, settings: Settings) -> bool:
    key = _validate_image_key(image_key)
    return media_exists(key, settings)


def delete_product_image_if_unreferenced(
    db: Session,
    image_key: str | None,
    settings: Settings,
) -> None:
    if not image_key:
        return
    referenced_by_product = db.scalar(
        select(Product.id).where(Product.image_path == image_key).limit(1)
    )
    referenced_by_sample = db.scalar(
        select(RegistrationBatchSample.id)
        .where(RegistrationBatchSample.image_path == image_key)
        .limit(1)
    )
    if referenced_by_product is None and referenced_by_sample is None:
        delete_product_image(image_key, settings)


async def store_product_image(upload: UploadFile, settings: Settings) -> str:
    return await _store_image_upload(
        upload,
        settings,
        storage_directory="product_images",
        image_label="product image",
        validate_upload_metadata=True,
    )


async def store_price_report_receipt(upload: UploadFile, settings: Settings) -> str:
    return await _store_image_upload(
        upload,
        settings,
        storage_directory="price_report_receipts",
        image_label="receipt image",
    )


async def _store_image_upload(
    upload: UploadFile,
    settings: Settings,
    *,
    storage_directory: str,
    image_label: str,
    validate_upload_metadata: bool = False,
) -> str:
    try:
        raw_image = await upload.read(MAX_IMAGE_SIZE + 1)
        if len(raw_image) > MAX_IMAGE_SIZE:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"{image_label.capitalize()} files must be 5 MB or smaller",
            )
        with Image.open(BytesIO(raw_image)) as source:
            source.verify()
        with Image.open(BytesIO(raw_image)) as source:
            image_format = source.format
            if image_format not in ALLOWED_FORMATS:
                raise HTTPException(
                    status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                    detail=f"Upload a JPEG, PNG, or WebP {image_label}",
                )
            if (
                source.width > MAX_IMAGE_DIMENSION
                or source.height > MAX_IMAGE_DIMENSION
                or source.width * source.height > 20_000_000
            ):
                raise HTTPException(
                    status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    detail=f"{image_label.capitalize()} dimensions exceed the allowed limit",
                )
            image, extension, content_types, extensions = ALLOWED_FORMATS[image_format]
            if validate_upload_metadata:
                declared_type = (upload.content_type or "").split(";", 1)[0].strip().lower()
                declared_extension = Path(upload.filename or "").suffix.lower()
                if declared_type not in content_types or declared_extension not in extensions:
                    raise HTTPException(
                        status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
                        detail="Image MIME type, file extension, and image content must match",
                    )
            if image == "JPEG":
                converted = source.convert("RGB")
            else:
                converted = source.convert("RGBA")
            relative_path = Path(storage_directory) / f"{uuid4().hex}{extension}"
            stored_image = BytesIO()
            converted.save(stored_image, format=image)
            image_bytes = stored_image.getvalue()
            image_key = relative_path.as_posix()
            _media_storage(settings).put(
                image_key,
                image_bytes,
                next(iter(content_types)),
            )
    except HTTPException:
        raise
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as error:
        raise HTTPException(
            status_code=status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            detail="The uploaded file is not a valid supported image",
        ) from error
    finally:
        await upload.close()
    return relative_path.as_posix()
