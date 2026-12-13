from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Product, RegistrationBatch


def registration_batch_status(db: Session, batch_id: UUID) -> str:
    batch = db.get(RegistrationBatch, batch_id)
    if batch is None:
        raise ValueError(f"Registration batch {batch_id} does not exist")
    if batch.status == "CLOSED":
        return "CLOSED"

    statuses = db.scalars(
        select(Product.approval_status).where(Product.registration_batch_id == batch_id)
    ).all()
    if not statuses:
        return "DRAFT" if batch.master_sample is not None else "PENDING_REVIEW"
    if "RECALLED" in statuses:
        return "RECALLED"
    if "SUSPENDED" in statuses:
        return "SUSPENDED"
    if "DRAFT" in statuses:
        return "DRAFT"
    if all(status == "APPROVED" for status in statuses):
        return "APPROVED"
    if all(status == "REJECTED" for status in statuses):
        return "REJECTED"
    if "APPROVED" in statuses:
        return "PARTIALLY_APPROVED"
    return "PENDING_REVIEW"


def synchronize_registration_batch_status(db: Session, batch_id: UUID) -> str:
    batch = db.get(RegistrationBatch, batch_id)
    if batch is None:
        raise ValueError(f"Registration batch {batch_id} does not exist")
    batch.status = registration_batch_status(db, batch_id)
    return batch.status
