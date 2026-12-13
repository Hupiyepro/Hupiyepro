import re
from pathlib import Path

import pytest
import qrcode

from app.qr_codes import create_product_qr_print_pdf


@pytest.fixture(scope="module")
def qr_label_images(tmp_path_factory) -> list[Path]:
    directory = tmp_path_factory.mktemp("product-qr-labels")
    paths = []
    for index in range(1000):
        path = directory / f"qr-{index:03}.png"
        qrcode.make(f"QA-QR-TOKEN-{index:03}").save(path)
        paths.append(path)
    return paths


@pytest.mark.parametrize(
    ("label_count", "expected_pages"),
    [(1, 1), (10, 1), (12, 1), (13, 2), (24, 2), (25, 3), (100, 9), (1000, 84)],
)
def test_product_qr_print_pdf_has_twelve_labels_per_page_and_no_extra_pages(
    qr_label_images: list[Path], label_count: int, expected_pages: int
) -> None:
    labels = [
        (f"QA-SERIAL-{index:03}", path)
        for index, path in enumerate(qr_label_images[:label_count])
    ]

    pdf_content = create_product_qr_print_pdf(labels)

    assert len(re.findall(rb"/Type\s*/Page\b", pdf_content)) == expected_pages
    media_boxes = re.findall(
        rb"/MediaBox\s*\[\s*0\s+0\s+([\d.]+)\s+([\d.]+)\s*\]",
        pdf_content,
    )
    assert len(media_boxes) == expected_pages
    for width, height in media_boxes:
        assert float(width) == pytest.approx(595.2756, abs=0.01)
        assert float(height) == pytest.approx(841.8898, abs=0.01)
    for serial_number, _ in labels:
        assert pdf_content.count(serial_number.encode()) == 1


def test_batch_qr_pdf_contains_only_product_name_and_serial_below_qr(
    qr_label_images: list[Path],
) -> None:
    pdf_content = create_product_qr_print_pdf(
        [
            (
                "QA-SERIAL-001",
                qr_label_images[0],
                "QA Rice",
                "DO-NOT-PRINT-CODE",
                "DO-NOT-PRINT-BATCH",
                "NOT APPROVED",
            )
        ],
        include_approval_status=True,
        batch_label_format=True,
    )

    assert len(re.findall(rb"/Type\s*/Page\b", pdf_content)) == 1
    assert b"QA Rice" in pdf_content
    assert b"QA-SERIAL-001" in pdf_content
    assert pdf_content.index(b"QA Rice") < pdf_content.index(b"QA-SERIAL-001")
    assert b"DO-NOT-PRINT-CODE" not in pdf_content
    assert b"DO-NOT-PRINT-BATCH" not in pdf_content
    assert b"NOT APPROVED" not in pdf_content


def test_product_qr_print_pdf_rejects_duplicate_serials(qr_label_images: list[Path]) -> None:
    with pytest.raises(ValueError, match="duplicate serial numbers"):
        create_product_qr_print_pdf(
            [
                ("QA-DUPLICATE-SERIAL", qr_label_images[0]),
                ("QA-DUPLICATE-SERIAL", qr_label_images[1]),
            ]
        )


def test_product_qr_print_pdf_rejects_duplicate_qr_images(qr_label_images: list[Path]) -> None:
    with pytest.raises(ValueError, match="duplicate QR images"):
        create_product_qr_print_pdf(
            [
                ("QA-SERIAL-001", qr_label_images[0]),
                ("QA-SERIAL-002", qr_label_images[0]),
            ]
        )
