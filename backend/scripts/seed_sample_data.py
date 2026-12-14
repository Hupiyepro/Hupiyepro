"""Create or remove clearly labelled sample data.

Run from the backend folder:

    .venv\\Scripts\\python.exe -m scripts.seed_sample_data
    .venv\\Scripts\\python.exe -m scripts.seed_sample_data --remove --dry-run
    .venv\\Scripts\\python.exe -m scripts.seed_sample_data --remove

Products, approvals, batches, prices and cities go through the real API handlers, so
codes, serials and QR images are generated as usual. Everything is owned by a disabled
"sample-data" account that cannot log in; --remove deletes what that account owns.
"""

import argparse
import random
import secrets
from datetime import UTC, date, datetime, timedelta
from io import BytesIO

from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import delete, or_, select

from app.api.v1.auth import require_government_admin
from app.config import get_settings
from app.database import SessionLocal
from app.main import app
from app.models import (
    AuditLog,
    City,
    Importer,
    Manufacturer,
    Product,
    ProductApprovalHistory,
    ProductBatch,
    ProductCategory,
    ProductPrice,
    ProductQrCode,
    ProductRecall,
    ProductScan,
    ProductSerial,
    QualityInspection,
    Region,
    SecurityAlert,
    User,
)
from app.qr_codes import resolve_media_path
from app.security import hash_password

SAMPLE_USERNAME = "sample-data"
API = "/api/v1/admin"
NOTE = "Sample record for testing. Not a real product or a government approval."

LOCATIONS = {
    "Banaadir": ["Mogadishu"],
    "Woqooyi Galbeed": ["Hargeisa", "Berbera"],
    "Nugaal": ["Garowe"],
    "Bari": ["Bosaso"],
    "Lower Juba": ["Kismayo"],
    "Bay": ["Baidoa"],
}
CATEGORIES = ["Food", "Beverages", "Personal Care", "Household"]
MANUFACTURERS = {
    "Sample Foods Factory": "Somalia",
    "Sample Beverages Company": "Somalia",
    "Sample Home Care Industries": "Turkey",
}
IMPORTERS = {"Sample Import Trading": "Somalia", "Sample Port Logistics": "Somalia"}

FOODS, DRINKS, CARE = MANUFACTURERS
# name, brand, category, manufacturer, origin, retail USD, final status, shape, colour
PRODUCTS = [
    ("Sample Basmati Rice 5 kg", "Demo Harvest", "Food", FOODS, "India", "7.50", "APPROVED", "bag", "#d9a441"),
    ("Sample Wheat Flour 10 kg", "Demo Harvest", "Food", FOODS, "Turkey", "8.00", "APPROVED", "bag", "#c98b5b"),
    ("Sample Spaghetti 500 g", "Demo Harvest", "Food", FOODS, "Turkey", "0.90", "APPROVED", "box", "#e0b23c"),
    ("Sample Sunflower Oil 3 L", "Demo Kitchen", "Food", FOODS, "Turkey", "6.25", "APPROVED", "bottle", "#e6b800"),
    ("Sample Milk Powder 900 g", "Demo Kitchen", "Food", FOODS, "Kenya", "9.50", "APPROVED", "can", "#4a90d9"),
    ("Sample Drinking Water 1.5 L", "Demo Spring", "Beverages", DRINKS, "Somalia", "0.50", "APPROVED", "bottle", "#3fa7d6"),
    ("Sample Mango Juice 1 L", "Demo Spring", "Beverages", DRINKS, "Somalia", "1.40", "APPROVED", "box", "#f28c28"),
    ("Sample Black Tea 250 g", "Demo Spring", "Beverages", DRINKS, "Kenya", "2.20", "APPROVED", "box", "#8c4a2f"),
    ("Sample Bath Soap 125 g", "Demo Care", "Personal Care", CARE, "Turkey", "0.75", "APPROVED", "box", "#5bb58a"),
    ("Sample Toothpaste 100 ml", "Demo Care", "Personal Care", CARE, "Turkey", "1.25", "DRAFT", "box", "#2f9e9e"),
    ("Sample Laundry Powder 1 kg", "Demo Home", "Household", CARE, "Turkey", "2.80", "PENDING_REVIEW", "bag", "#5a6fd6"),
    ("Sample Tomato Paste 400 g", "Demo Kitchen", "Food", FOODS, "Turkey", "1.10", "SUSPENDED", "can", "#c0392b"),
    ("Sample Canned Tuna 170 g", "Demo Kitchen", "Food", FOODS, "Somalia", "1.60", "RECALLED", "can", "#34607a"),
]
EXPIRED_PRODUCT = "Sample Milk Powder 900 g"
STATUS_ACTIONS = {
    "DRAFT": [],
    "PENDING_REVIEW": ["SUBMIT"],
    "APPROVED": ["SUBMIT", "APPROVE"],
    "SUSPENDED": ["SUBMIT", "APPROVE", "SUSPEND"],
    "RECALLED": ["SUBMIT", "APPROVE", "RECALL"],
}
SCAN_RESULT = {"APPROVED": "VERIFIED", "SUSPENDED": "SUSPENDED", "RECALLED": "RECALLED"}


def draw_image(name: str, brand: str, shape: str, colour: str) -> bytes:
    image = Image.new("RGB", (800, 800), "#f4f7f4")
    draw = ImageDraw.Draw(image)
    if shape == "bottle":
        draw.rounded_rectangle((350, 90, 450, 190), 16, fill="#333333")
        draw.rounded_rectangle((270, 170, 530, 680), 70, fill=colour)
    elif shape == "can":
        draw.rectangle((240, 190, 560, 640), fill=colour)
        draw.ellipse((240, 590, 560, 690), fill=colour)
        draw.ellipse((240, 140, 560, 240), fill="#d5d9dc", outline="#9aa0a4", width=5)
    elif shape == "bag":
        draw.polygon([(250, 130), (550, 130), (590, 680), (210, 680)], fill=colour)
        draw.line((250, 165, 550, 165), fill="#ffffff", width=6)
    else:
        draw.rounded_rectangle((230, 130, 570, 680), 14, fill=colour)
    draw.rounded_rectangle((255, 310, 545, 520), 14, fill="#ffffff")

    def centred(value: str, y: int, size: int, fill: str) -> None:
        draw.text((400, y), value, font=ImageFont.load_default(size=size), fill=fill, anchor="mm")

    centred(brand, 365, 36, "#222222")
    words, lines = name.removeprefix("Sample ").split(), [""]
    for word in words:
        if len(f"{lines[-1]} {word}") > 17:
            lines.append("")
        lines[-1] = f"{lines[-1]} {word}".strip()
    for index, line in enumerate(lines):
        centred(line, 425 + index * 38, 28, "#444444")
    draw.rectangle((0, 715, 800, 800), fill="#b91c1c")
    centred("SAMPLE - NOT A REAL PRODUCT", 757, 38, "#ffffff")
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def call(client: TestClient, method: str, path: str, **kwargs) -> dict:
    response = client.request(method, f"{API}{path}", **kwargs)
    if response.status_code >= 400:
        raise RuntimeError(f"{method} {path} failed: {response.status_code} {response.text}")
    return response.json()


def existing_ids(model) -> dict:
    with SessionLocal() as db:
        return {name: str(item_id) for item_id, name in db.execute(select(model.id, model.name))}


def ensure_locations(client: TestClient) -> list[str]:
    regions = existing_ids(Region)
    city_ids = []
    for region, cities in LOCATIONS.items():
        region_id = regions.get(region) or call(
            client, "POST", "/locations/regions", json={"name": region}
        )["id"]
        with SessionLocal() as db:
            known = {c.name: str(c.id) for c in db.scalars(select(City).where(City.region_id == region_id))}
        for city in cities:
            city_ids.append(
                known.get(city)
                or call(
                    client, "POST", "/locations/cities", json={"name": city, "region_id": region_id}
                )["id"]
            )
    return city_ids


def seed() -> None:
    with SessionLocal() as db:
        if db.scalar(select(User.id).where(User.username == SAMPLE_USERNAME)):
            raise SystemExit("Sample data already exists. Run with --remove first to recreate it.")
        owner = User(
            username=SAMPLE_USERNAME,
            password_hash=hash_password(secrets.token_urlsafe(48)),
            is_active=False,
        )
        db.add(owner)
        db.commit()

    app.dependency_overrides[require_government_admin] = lambda: owner
    try:
        create_records(TestClient(app, client=("127.0.0.1", 50000)), owner)
    except BaseException:
        print("Seeding failed; removing the partial sample data.")
        remove(dry_run=False)
        raise
    finally:
        app.dependency_overrides.pop(require_government_admin, None)


def create_records(client: TestClient, owner: User) -> None:
    rng = random.Random(42)
    today = date.today()
    now = datetime.now(UTC)
    city_ids = ensure_locations(client)

    categories = existing_ids(ProductCategory)
    for name in CATEGORIES:
        if name not in categories:
            categories[name] = call(client, "POST", "/products/categories", json={"name": name})["id"]
    organizations = {}
    for path, model, rows in (
        ("manufacturers", Manufacturer, MANUFACTURERS),
        ("importers", Importer, IMPORTERS),
    ):
        known = existing_ids(model)
        for name, country in rows.items():
            organizations[name] = known.get(name) or call(
                client, "POST", f"/products/{path}", json={"name": name, "country": country}
            )["id"]

    scannable = []
    for index, row in enumerate(PRODUCTS, start=1):
        name, brand, category, manufacturer, origin, price, status, shape, colour = row
        product = call(
            client,
            "POST",
            "/products",
            data={
                "name": name,
                "brand": brand,
                "category_id": categories[category],
                "manufacturer_id": organizations[manufacturer],
                "importer_id": organizations[list(IMPORTERS)[index % 2]],
                "country_of_origin": origin,
                "description": NOTE,
            },
            files={"file": ("sample.png", draw_image(name, brand, shape, colour), "image/png")},
        )
        product_id = product["id"]
        reviewed = status not in {"DRAFT", "PENDING_REVIEW"}
        expired = name == EXPIRED_PRODUCT
        batch = call(
            client,
            "POST",
            f"/products/{product_id}/batches",
            json={
                "batch_code": f"SAMPLE-{index:03d}",
                "manufacture_date": str(today - timedelta(days=500 if expired else 60)),
                "expiry_date": str(today + timedelta(days=-20 if expired else 400)),
                "quantity": 2,
                "quality_status": "PASSED" if reviewed else "PENDING",
                "inspection_status": "PASSED" if reviewed else "NOT_INSPECTED",
            },
        )
        for price_type, amount in (
            ("MAXIMUM_RETAIL", price),
            ("WHOLESALE", f"{float(price) * 0.8:.2f}"),
        ):
            call(
                client,
                "POST",
                "/prices",
                json={
                    "product_id": product_id,
                    "price_type": price_type,
                    "amount": amount,
                    "currency": "USD",
                    "effective_from": str(today - timedelta(days=30)),
                },
            )
        call(
            client,
            "PUT",
            f"/products/{product_id}/cities",
            json={"city_ids": rng.sample(city_ids, k=rng.randint(2, 5))},
        )
        for action in STATUS_ACTIONS[status]:
            call(
                client,
                "POST",
                f"/products/{product_id}/approval",
                json={"action": action, "note": NOTE},
            )

        with SessionLocal() as db:
            if reviewed:
                # One result for the product QR and one for the package batch.
                for batch_id in (None, batch["id"]):
                    db.add(
                        QualityInspection(
                            product_id=product_id,
                            batch_id=batch_id,
                            inspector_user_id=owner.id,
                            result="PASS",
                            notes=NOTE,
                        )
                    )
            if status == "RECALLED":
                db.add(
                    ProductRecall(
                        product_id=product_id,
                        reason="Sample recall notice for testing.",
                        announced_by_user_id=owner.id,
                    )
                )
            if status == "SUSPENDED":
                db.add(
                    SecurityAlert(
                        product_id=product_id,
                        alert_type="SAMPLE_ALERT",
                        severity="MEDIUM",
                        description="Sample security alert for testing.",
                        created_by_user_id=owner.id,
                    )
                )
            db.commit()
        if status in SCAN_RESULT:
            scannable.append((product_id, SCAN_RESULT[status]))
        print(f"  {product['product_code']}  {product['serial_number']:<6} {status:<15} {name}")

    with SessionLocal() as db:
        for days_ago in range(14):
            for _ in range(rng.randint(3, 9)):
                product_id, result = rng.choice(scannable)
                db.add(
                    ProductScan(
                        product_id=product_id,
                        city_id=rng.choice(city_ids),
                        scan_type="CUSTOMER_QR_SCAN",
                        result=result,
                        scanned_at=now - timedelta(days=days_ago, minutes=rng.randint(1, 600)),
                    )
                )
        db.commit()
    print(f"Created {len(PRODUCTS)} sample products. Remove them with --remove.")


def remove(*, dry_run: bool) -> None:
    settings = get_settings()
    with SessionLocal() as db:
        owner_id = db.scalar(select(User.id).where(User.username == SAMPLE_USERNAME))
        if owner_id is None:
            raise SystemExit("There is no sample data to remove.")
        products = select(Product.id).where(Product.created_by_user_id == owner_id)
        batches = select(ProductBatch.id).where(ProductBatch.product_id.in_(products))
        serials = select(ProductSerial.id).where(ProductSerial.batch_id.in_(batches))
        paths = [
            path
            for statement in (
                select(Product.image_path).where(Product.id.in_(products)),
                select(ProductQrCode.image_path).where(ProductQrCode.product_id.in_(products)),
                select(ProductSerial.qr_image_path).where(ProductSerial.batch_id.in_(batches)),
            )
            for path in db.scalars(statement)
            if path
        ]

        def drop(label: str, statement) -> None:
            count = db.execute(statement.execution_options(synchronize_session=False)).rowcount
            print(f"  {label}: {count}")

        drop(
            "scans",
            delete(ProductScan).where(
                or_(ProductScan.product_id.in_(products), ProductScan.product_serial_id.in_(serials))
            ),
        )
        for model in (
            SecurityAlert,
            QualityInspection,
            ProductRecall,
            ProductPrice,
            ProductApprovalHistory,
        ):
            drop(model.__tablename__, delete(model).where(model.product_id.in_(products)))
        drop("package serials", delete(ProductSerial).where(ProductSerial.batch_id.in_(batches)))
        drop("batches", delete(ProductBatch).where(ProductBatch.product_id.in_(products)))
        drop("products", delete(Product).where(Product.created_by_user_id == owner_id))
        for model, names, column in (
            (Manufacturer, MANUFACTURERS, Product.manufacturer_id),
            (Importer, IMPORTERS, Product.importer_id),
        ):
            in_use = select(column).where(column.is_not(None))
            drop(
                model.__tablename__,
                delete(model).where(model.name.in_(list(names)), model.id.not_in(in_use)),
            )
        drop("audit entries", delete(AuditLog).where(AuditLog.actor_user_id == owner_id))
        drop("sample account", delete(User).where(User.id == owner_id))
        print(f"  image files: {len(paths)}")
        if dry_run:
            db.rollback()
            print("Dry run: nothing was deleted.")
            return
        db.commit()
    for path in paths:
        resolve_media_path(path, settings).unlink(missing_ok=True)
    print("Sample data removed. Categories, regions and cities were kept.")


def main() -> None:
    parser = argparse.ArgumentParser(description="Create or remove HUBIYE PRO sample data")
    parser.add_argument("--remove", action="store_true", help="delete the sample data")
    parser.add_argument("--dry-run", action="store_true", help="with --remove, only show counts")
    args = parser.parse_args()
    if args.dry_run and not args.remove:
        parser.error("--dry-run only works with --remove")
    if args.remove:
        remove(dry_run=args.dry_run)
    else:
        seed()


if __name__ == "__main__":
    main()
