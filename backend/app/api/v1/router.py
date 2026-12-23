from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import inspect, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api.v1.admin import router as admin_router
from app.api.v1.auth import router as auth_router
from app.api.v1.customers import (
    customer_auth_router,
    customer_router,
    public_router,
)
from app.api.v1.pricing import admin_router as pricing_admin_router
from app.api.v1.pricing import customer_router as pricing_customer_router
from app.api.v1.products import router as products_router
from app.api.v1.registration_batches import router as registration_batches_router
from app.api.v1.verification import router as verification_router
from app.database import get_db
from app.models import Base

router = APIRouter()
router.include_router(auth_router)
router.include_router(customer_auth_router)
router.include_router(public_router)
router.include_router(customer_router)
router.include_router(admin_router)
router.include_router(products_router)
router.include_router(registration_batches_router)
router.include_router(verification_router)
router.include_router(pricing_admin_router)
router.include_router(pricing_customer_router)


@router.get("/health/database", tags=["health"])
def database_health(db: Annotated[Session, Depends(get_db)]) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
        existing_tables = set(inspect(db.get_bind()).get_table_names())
    except SQLAlchemyError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection unavailable",
        ) from error
    if not set(Base.metadata.tables).issubset(existing_tables):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database schema is not up to date",
        )
    return {"status": "ok", "database": "connected"}
