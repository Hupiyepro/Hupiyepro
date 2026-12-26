import hashlib
import secrets
from collections.abc import Sequence
from html import escape
from io import BytesIO
from pathlib import Path
from typing import BinaryIO
from uuid import UUID, uuid4

import qrcode
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.config import Settings
from app.media_storage import LocalMediaStorage


def hash_verification_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_verification_token() -> str:
    return secrets.token_urlsafe(32)


def draw_centered_fitted_line(
    pdf: canvas.Canvas,
    value: str,
    font: str,
    font_size: float,
    x: float,
    width: float,
    y: float,
) -> None:
    natural_width = stringWidth(value, font, font_size)
    horizontal_scale = min(100, width / natural_width * 100) if natural_width else 100
    displayed_width = natural_width * horizontal_scale / 100
    text = pdf.beginText()
    text.setFont(font, font_size)
    text.setHorizScale(horizontal_scale)
    text.setTextOrigin(x + (width - displayed_width) / 2, y)
    text.textLine(value)
    pdf.drawText(text)


def wrap_centered_label_text(
    value: str, font: str, font_size: float, width: float, max_lines: int = 8
) -> tuple[list[str], float]:
    while font_size >= 5.5:
        words = value.split()
        lines: list[str] = []
        current = ""

        for word in words:
            candidate = f"{current} {word}".strip()
            if stringWidth(candidate, font, font_size) <= width:
                current = candidate
                continue
            if current:
                lines.append(current)
                current = ""
            if stringWidth(word, font, font_size) <= width:
                current = word
                continue
            chunk = ""
            for character in word:
                if chunk and stringWidth(chunk + character, font, font_size) > width:
                    lines.append(chunk)
                    chunk = character
                else:
                    chunk += character
            current = chunk

        if current:
            lines.append(current)
        if len(lines) <= max_lines:
            return lines, font_size
        font_size -= 0.25
    raise ValueError("Product name cannot fit within a QR label")


def save_qr_image(token: str, serial_id: UUID, settings: Settings) -> str:
    relative_path = f"qr/{serial_id}-{uuid4().hex}.png"
    verification_url = (
        f"{settings.public_verification_base_url.rstrip('/')}/verify/{token}"
    )
    code = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=8,
        border=4,
    )
    code.add_data(verification_url)
    code.make(fit=True)
    image = BytesIO()
    code.make_image(fill_color="black", back_color="white").save(image, format="PNG")
    LocalMediaStorage(settings.media_storage_dir).put(
        relative_path,
        image.getvalue(),
        "image/png",
    )
    return relative_path


def resolve_media_path(relative_path: str, settings: Settings) -> Path:
    return LocalMediaStorage(settings.media_storage_dir).path_for(relative_path)


def create_label_sheet(image_paths: list[tuple], destination: BinaryIO) -> None:
    document = SimpleDocTemplate(
        destination,
        pagesize=A4,
        leftMargin=13 * mm,
        rightMargin=13 * mm,
        topMargin=13 * mm,
        bottomMargin=13 * mm,
        title="HUBIYE PRO Product QR Labels",
    )
    cell_width = 58 * mm
    qr_width = 34 * mm
    styles = getSampleStyleSheet()
    cells = []
    for label in image_paths:
        serial_number, path = label[:2]
        product_name = label[2] if len(label) > 2 else ""
        product_code = label[3] if len(label) > 3 else ""
        batch_code = label[4] if len(label) > 4 else ""
        generated_at = label[5] if len(label) > 5 else None
        image_source = BytesIO(path) if isinstance(path, bytes) else str(path)
        image = Image(image_source, width=qr_width, height=qr_width)
        image.hAlign = "CENTER"
        cells.append(
            [
                image,
                Spacer(1, 2 * mm),
                Paragraph(escape(f"Serial: {serial_number}"), styles["BodyText"]),
                Paragraph(escape(product_name), styles["BodyText"]),
                Paragraph(
                    escape(f"Code: {product_code}  |  Batch: {batch_code}"),
                    styles["BodyText"],
                ),
                Paragraph(
                    escape(
                        f"Generated: {generated_at.strftime('%Y-%m-%d') if generated_at else '—'}"
                    ),
                    styles["BodyText"],
                ),
            ]
        )
    rows = [cells[index : index + 3] for index in range(0, len(cells), 3)]
    for row in rows:
        while len(row) < 3:
            row.append("")
    table = Table(
        rows,
        colWidths=[cell_width] * 3,
        rowHeights=[68 * mm] * len(rows),
    )
    table.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#dce8dd")),
                ("BACKGROUND", (0, 0), (-1, -1), colors.white),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4 * mm),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4 * mm),
                ("TOPPADDING", (0, 0), (-1, -1), 3 * mm),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3 * mm),
            ]
        )
    )
    document.build([table])
    return destination.getvalue() if hasattr(destination, "getvalue") else None


def create_product_qr_print_pdf(
    labels: Sequence[tuple],
    *,
    include_approval_status: bool = False,
    batch_label_format: bool = False,
) -> bytes:
    if not labels:
        raise ValueError("At least one product QR label is required")

    serial_numbers = [label[0] for label in labels]
    image_identities = [
        hashlib.sha256(label[1]).digest()
        if isinstance(label[1], bytes)
        else Path(label[1]).resolve()
        for label in labels
    ]
    if len(serial_numbers) != len(set(serial_numbers)):
        raise ValueError("Product QR labels contain duplicate serial numbers")
    if len(image_identities) != len(set(image_identities)):
        raise ValueError("Product QR labels contain duplicate QR images")

    output = BytesIO()
    pdf = canvas.Canvas(output, pagesize=A4, pageCompression=0)
    pdf.setTitle("HUBIYE PRO Product QR Code Printing")
    pdf.setAuthor("HUBIYE PRO Government Portal")

    page_width, page_height = A4
    margin = 8 * mm
    cell_width = (page_width - 2 * margin) / 3
    cell_height = (page_height - 2 * margin) / 4
    qr_size = 29 * mm if batch_label_format else 42 * mm

    for index, label in enumerate(labels):
        serial_number, image_data = label[:2]
        product_name = str(label[2]) if len(label) > 2 else ""
        product_code = str(label[3]) if len(label) > 3 else ""
        batch_code = str(label[4]) if len(label) > 4 else ""
        approval_status = (
            str(label[5]) if include_approval_status and len(label) > 5 else None
        )
        if isinstance(image_data, bytes):
            image_source = ImageReader(BytesIO(image_data))
        else:
            image_path = Path(image_data)
            if not image_path.is_file():
                raise FileNotFoundError(f"QR image not found for serial {serial_number}")
            image_source = str(image_path)

        column = index % 3
        row = (index // 3) % 4
        cell_x = margin + column * cell_width
        cell_y = page_height - margin - (row + 1) * cell_height

        if batch_label_format and not product_name.strip():
            raise ValueError("Batch QR labels require a product name")

        if not batch_label_format:
            pdf.setStrokeColor(colors.HexColor("#dce8dd"))
            pdf.setLineWidth(0.45)
            pdf.roundRect(
                cell_x + 2 * mm,
                cell_y + 2 * mm,
                cell_width - 4 * mm,
                cell_height - 4 * mm,
                2 * mm,
                stroke=1,
                fill=0,
            )
        pdf.drawImage(
            image_source,
            cell_x + (cell_width - qr_size) / 2,
            cell_y + (39 * mm if batch_label_format else 23 * mm),
            width=qr_size,
            height=qr_size,
            preserveAspectRatio=True,
            anchor="c",
            mask="auto",
        )

        if batch_label_format:
            name_lines, name_font_size = wrap_centered_label_text(
                product_name,
                "Helvetica",
                7.2,
                cell_width - 10 * mm,
            )
            for line_index, line in enumerate(reversed(name_lines)):
                draw_centered_fitted_line(
                    pdf,
                    line,
                    "Helvetica",
                    name_font_size,
                    cell_x,
                    cell_width,
                    cell_y + 19 * mm + line_index * 2.5 * mm,
                )
            draw_centered_fitted_line(
                pdf,
                serial_number,
                "Helvetica-Bold",
                7.5,
                cell_x,
                cell_width,
                cell_y + 12 * mm,
            )
        else:
            draw_centered_fitted_line(
                pdf,
                serial_number,
                "Helvetica-Bold",
                8,
                cell_x,
                cell_width,
                cell_y + 18 * mm,
            )
            if product_name:
                draw_centered_fitted_line(
                    pdf, product_name, "Helvetica", 7, cell_x, cell_width, cell_y + 11 * mm
                )
        if (product_code or batch_code) and not batch_label_format:
            draw_centered_fitted_line(
                pdf,
                " · ".join(value for value in (product_code, batch_code) if value),
                "Helvetica",
                6,
                cell_x,
                cell_width,
                cell_y + 5 * mm,
            )
        if approval_status is not None and not batch_label_format:
            status_color = (
                colors.HexColor("#064e3b")
                if approval_status == "APPROVED"
                else colors.HexColor("#9b1c1c")
            )
            pdf.setFillColor(status_color)
            draw_centered_fitted_line(
                pdf,
                "APPROVED"
                if approval_status == "APPROVED"
                else f"NOT APPROVED · {approval_status}",
                "Helvetica-Bold",
                5.5,
                cell_x,
                cell_width,
                cell_y + 1.2 * mm,
            )

        if (index + 1) % 12 == 0 and index + 1 < len(labels):
            pdf.showPage()

    pdf.save()
    return output.getvalue()
