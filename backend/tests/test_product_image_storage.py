import asyncio
from io import BytesIO

import pytest
from fastapi import HTTPException, UploadFile
from PIL import Image
from starlette.datastructures import Headers

from app.media_storage import LocalMediaStorage, content_type_for_media_key
from app.product_images import (
    delete_product_image,
    product_image_exists,
    read_product_image,
    store_price_report_receipt,
    store_product_image,
)
from app.qr_codes import save_qr_image


def image_upload(*, filename: str = "product.png", content_type: str = "image/png") -> UploadFile:
    stream = BytesIO()
    Image.new("RGB", (4, 4), color="green").save(stream, format="PNG")
    return UploadFile(
        file=BytesIO(stream.getvalue()),
        filename=filename,
        headers=Headers({"content-type": content_type}),
    )


def test_local_product_image_upload_read_and_delete(test_settings) -> None:
    image_key = asyncio.run(store_product_image(image_upload(), test_settings))
    stored_image = read_product_image(image_key, test_settings)

    assert image_key.startswith("product_images/")
    assert product_image_exists(image_key, test_settings)
    assert stored_image is not None
    assert stored_image.content_type == "image/png"
    with Image.open(BytesIO(stored_image.content)) as image:
        assert image.format == "PNG"

    delete_product_image(image_key, test_settings)

    assert not product_image_exists(image_key, test_settings)
    assert read_product_image(image_key, test_settings) is None


@pytest.mark.parametrize(
    ("key", "content", "content_type"),
    [
        ("product_images/existing.jpg", b"product", "image/jpeg"),
        ("qr/existing.png", b"qr", "image/png"),
        ("price_report_receipts/existing.webp", b"receipt", "image/webp"),
    ],
)
def test_local_adapter_preserves_keys_for_all_media_categories(
    test_settings, key: str, content: bytes, content_type: str
) -> None:
    storage = LocalMediaStorage(test_settings.media_storage_dir)
    storage.put(key, content, content_type)

    stored = storage.read(key)

    assert storage.path_for(key).relative_to(test_settings.media_storage_dir).as_posix() == key
    assert stored is not None
    assert stored.content == content
    assert stored.content_type == content_type
    assert storage.exists(key)
    storage.delete(key)
    assert not storage.exists(key)


def test_qr_generation_uses_the_shared_local_storage(test_settings) -> None:
    from uuid import uuid4

    key = save_qr_image("test-token", uuid4(), test_settings)

    assert key.startswith("qr/")
    assert LocalMediaStorage(test_settings.media_storage_dir).exists(key)


def test_receipt_upload_uses_the_shared_local_storage(test_settings) -> None:
    key = asyncio.run(store_price_report_receipt(image_upload(), test_settings))

    assert key.startswith("price_report_receipts/")
    stored = LocalMediaStorage(test_settings.media_storage_dir).read(key)
    assert stored is not None
    assert stored.content_type == content_type_for_media_key(key)


@pytest.mark.parametrize(
    "key",
    [
        "../outside.png",
        "product_images/../../outside.png",
        "qr/not-a-png.jpg",
        "other/image.png",
        "product_images\\outside.png",
    ],
)
def test_local_adapter_rejects_invalid_media_keys(test_settings, key: str) -> None:
    storage = LocalMediaStorage(test_settings.media_storage_dir)

    with pytest.raises(ValueError, match="Media storage key|QR media keys"):
        storage.path_for(key)


@pytest.mark.parametrize(
    ("filename", "content_type"),
    [("product.jpg", "image/png"), ("product.png", "image/jpeg")],
)
def test_product_upload_rejects_mismatched_mime_and_extension(
    test_settings, filename: str, content_type: str
) -> None:
    with pytest.raises(HTTPException) as error:
        asyncio.run(
            store_product_image(
                image_upload(filename=filename, content_type=content_type),
                test_settings,
            )
        )

    assert error.value.status_code == 415
