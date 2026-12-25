import asyncio
from io import BytesIO

import pytest
from botocore.exceptions import ClientError
from fastapi import HTTPException, UploadFile
from PIL import Image
from starlette.datastructures import Headers

from app.product_images import (
    delete_product_image,
    product_image_exists,
    read_product_image,
    store_product_image,
)


class MemoryS3:
    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}

    def put_object(self, **kwargs):
        self.objects[kwargs["Key"]] = (kwargs["Body"], kwargs["ContentType"])

    def get_object(self, **kwargs):
        if kwargs["Key"] not in self.objects:
            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "GetObject")
        body, content_type = self.objects[kwargs["Key"]]
        return {"Body": BytesIO(body), "ContentType": content_type}

    def head_object(self, **kwargs):
        if kwargs["Key"] not in self.objects:
            raise ClientError({"Error": {"Code": "NoSuchKey"}}, "HeadObject")
        return {"ContentLength": len(self.objects[kwargs["Key"]][0])}

    def delete_object(self, **kwargs):
        self.objects.pop(kwargs["Key"], None)


def image_upload(*, filename: str = "product.png", content_type: str = "image/png") -> UploadFile:
    stream = BytesIO()
    Image.new("RGB", (4, 4), color="green").save(stream, format="PNG")
    return UploadFile(
        file=BytesIO(stream.getvalue()),
        filename=filename,
        headers=Headers({"content-type": content_type}),
    )


def test_s3_product_image_upload_read_and_delete(monkeypatch, test_settings) -> None:
    test_settings.product_image_storage_backend = "s3"
    test_settings.product_image_s3_bucket = "disposable-test-bucket"
    storage = MemoryS3()
    monkeypatch.setattr("app.product_images._s3_client", lambda _settings: storage)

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
