from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.models import ProductPrice
from app.schemas import PublicOfficialPrice


def current_prices_by_product(
    db: Session,
    product_ids: list[UUID],
    now: datetime | None = None,
) -> dict[UUID, list[ProductPrice]]:
    if not product_ids:
        return {}
    moment = now or datetime.now(UTC)
    rows = db.scalars(
        select(ProductPrice)
        .where(
            ProductPrice.product_id.in_(product_ids),
            ProductPrice.status == "ACTIVE",
            ProductPrice.effective_from <= moment,
            or_(ProductPrice.effective_until.is_(None), ProductPrice.effective_until > moment),
        )
        .order_by(
            ProductPrice.product_id,
            ProductPrice.price_type,
            ProductPrice.effective_from.desc(),
            ProductPrice.created_at.desc(),
        )
    ).all()
    latest_by_type: dict[UUID, dict[str, ProductPrice]] = {}
    for price in rows:
        product_prices = latest_by_type.setdefault(price.product_id, {})
        product_prices.setdefault(price.price_type, price)
    return {
        product_id: sorted(prices.values(), key=lambda price: price.price_type)
        for product_id, prices in latest_by_type.items()
    }


def public_official_prices(prices: list[ProductPrice]) -> list[PublicOfficialPrice]:
    return [
        PublicOfficialPrice(
            price_type=price.price_type,
            amount=price.official_mrp,
            currency=price.currency,
            effective_from=price.effective_from,
            effective_until=price.effective_until,
        )
        for price in prices
    ]
