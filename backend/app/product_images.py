import logging
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path, PurePosixPath
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status
from PIL import Image, UnidentifiedImageError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import Product, RegistrationBatchSample

logger = logging.getLogger(__name__)
MAX_IMAGE_SIZE = 5 * 1024 * 1024
MAX_IMAGE_DIMENSION = 6000
ALLOWED_FORMATS = {
    "JPEG": ("JPEG", ".jpg", {"image/jpeg"}, {".jpg", ".jpeg"}),
    "PNG": ("PNG", ".png", {"image/png"}, {".png"}),
    "WEBP": ("WEBP", ".webp", {"image/webp"}, {".webp"}),
}
FORMAT_BY_EXTENSION = {
    extension: image_format
    for image_format, (_, _, _, extensions) in ALLOWED_FORMATS.items()
    for extension in extensions
}


@dataclass(frozen=True)
class StoredProductImage:
    content: bytes
    content_type: str


def _validate_image_key(image_key: str) -> str:
    key = PurePosixPath(image_key)
    if (
        not image_key
        or key.is_absolute()
        or "\\" in image_key
        or len(key.parts) < 2
        or key.parts[0] != "product_images"
        or any(part in {"", ".", ".."} for part in key.parts)
    ):
        raise ValueError("Product image storage key is invalid")
    return key.as_posix()


def _s3_client(settings: Settings):
    import boto3

    if not settings.product_image_s3_bucket:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Product image storage is not configured",
        )
    return boto3.client(
        "s3",
        region_name=settings.product_image_s3_region,
        endpoint_url=settings.product_image_s3_endpoint_url,
        aws_access_key_id=(
            settings.product_image_s3_access_key_id.get_secret_value()
            if settings.product_image_s3_access_key_id
            else None
        ),
        aws_secret_access_key=(
            settings.product_image_s3_secret_access_key.get_secret_value()
            if settings.product_image_s3_secret_access_key
            else None
        ),
    )


def _provider_error(error: Exception, message: str) -> HTTPException:
    logger.exception("%s", message)
    return HTTPException(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        detail="Product image storage is temporarily unavailable",
    )


def _is_missing_object(error: Exception) -> bool:
    from botocore.exceptions import ClientError

    return isinstance(error, ClientError) and error.response.get("Error", {}).get(
        "Code"
    ) in {"404", "NoSuchKey", "NotFound"}


def delete_product_image(image_key: str, settings: Settings) -> None:
    key = _validate_image_key(image_key)
    if settings.product_image_storage_backend == "local":
        from app.qr_codes import resolve_media_path

        resolve_media_path(key, settings).unlink(missing_ok=True)
        return
    try:
        _s3_client(settings).delete_object(
            Bucket=settings.product_image_s3_bucket, Key=key
        )
    except Exception as error:
        raise _provider_error(error, "Unable to delete product image from object storage") from error


def read_product_image(image_key: str, settings: Settings) -> StoredProductImage | None:
    key = _validate_image_key(image_key)
    if settings.product_image_storage_backend == "local":
        from app.qr_codes import resolve_media_path

        path = resolve_media_path(key, settings)
        if not path.is_file():
            return None
        try:
            content_type = _content_type_for_key(key)
        except ValueError:
            return None
        return StoredProductImage(path.read_bytes(), content_type)

    try:
        response = _s3_client(settings).get_object(
            Bucket=settings.product_image_s3_bucket,
            Key=key,
        )
        body = response["Body"]
        try:
            return StoredProductImage(body.read(), _content_type_for_key(key))
        finally:
            body.close()
    except Exception as error:
        if _is_missing_object(error):
            return None
        raise _provider_error(error, "Unable to read product image from object storage") from error


def product_image_exists(image_key: str, settings: Settings) -> bool:
    key = _validate_image_key(image_key)
    if settings.product_image_storage_backend == "local":
        from app.qr_codes import resolve_media_path

        return resolve_media_path(key, settings).is_file()
    try:
        _s3_client(settings).head_object(Bucket=settings.product_image_s3_bucket, Key=key)
        return True
    except Exception as error:
        if _is_missing_object(error):
            return False
        raise _provider_error(error, "Unable to check product image in object storage") from error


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


def _content_type_for_key(key: str) -> str:
    extension_format = FORMAT_BY_EXTENSION.get(Path(key).suffix.lower())
    if extension_format is None:
        raise ValueError("Product image storage key has an unsupported extension")
    return next(iter(ALLOWED_FORMATS[extension_format][2]))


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
            if (
                settings.product_image_storage_backend == "s3"
                and storage_directory == "product_images"
            ):
                client = _s3_client(settings)
                try:
                    client.put_object(
                        Bucket=settings.product_image_s3_bucket,
                        Key=image_key,
                        Body=image_bytes,
                        ContentType=next(iter(content_types)),
                        CacheControl="private, max-age=3600",
                    )
                    verification = client.head_object(
                        Bucket=settings.product_image_s3_bucket,
                        Key=image_key,
                    )
                    if verification.get("ContentLength") != len(image_bytes):
                        raise OSError("Stored product image size did not match the upload")
                except Exception as error:
                    try:
                        client.delete_object(
                            Bucket=settings.product_image_s3_bucket,
                            Key=image_key,
                        )
                    except Exception:
                        logger.exception("Unable to clean up an unverified product image")
                    raise _provider_error(
                        error, "Unable to upload product image to object storage"
                    ) from error
                return image_key

            destination = settings.media_storage_dir / relative_path
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(image_bytes)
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
