from io import BytesIO
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status
from PIL import Image, UnidentifiedImageError

from app.config import Settings

MAX_IMAGE_SIZE = 5 * 1024 * 1024
MAX_IMAGE_DIMENSION = 6000
ALLOWED_FORMATS = {
    "JPEG": ("JPEG", ".jpg"),
    "PNG": ("PNG", ".png"),
    "WEBP": ("WEBP", ".webp"),
}


async def store_product_image(upload: UploadFile, settings: Settings) -> str:
    return await _store_image_upload(
        upload,
        settings,
        storage_directory="product_images",
        image_label="product image",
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
) -> str:
    raw_image = await upload.read(MAX_IMAGE_SIZE + 1)
    if len(raw_image) > MAX_IMAGE_SIZE:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"{image_label.capitalize()} files must be 5 MB or smaller",
        )
    try:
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
            image, extension = ALLOWED_FORMATS[image_format]
            if image == "JPEG":
                converted = source.convert("RGB")
            else:
                converted = source.convert("RGBA")
            relative_path = Path(storage_directory) / f"{uuid4().hex}{extension}"
            destination = settings.media_storage_dir / relative_path
            destination.parent.mkdir(parents=True, exist_ok=True)
            converted.save(destination, format=image)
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
