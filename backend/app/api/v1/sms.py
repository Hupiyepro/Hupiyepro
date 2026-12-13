from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.v1.auth import require_government_admin
from app.config import Settings, get_settings
from app.database import get_db
from app.models import SmsLog, User
from app.schemas import (
    SmsLogResponse,
    SmsProviderStatusResponse,
    SmsSettingsPatch,
    SmsStatsResponse,
    SmsTestRequest,
)
from app.sms_service import SmsError, TextBeeProvider, send_sms

router = APIRouter(prefix="/admin/sms", tags=["government SMS"])
DbSession = Annotated[Session, Depends(get_db)]
AdminUser = Annotated[User, Depends(require_government_admin)]
AppSettings = Annotated[Settings, Depends(get_settings)]


def _log_response(log: SmsLog) -> SmsLogResponse:
    return SmsLogResponse.model_validate(log, from_attributes=True)


@router.get("/stats", response_model=SmsStatsResponse)
def sms_stats(db: DbSession, _: AdminUser) -> SmsStatsResponse:
    month_start = datetime.now(UTC).replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    total = db.scalar(select(func.count(SmsLog.id))) or 0
    successful = db.scalar(select(func.count(SmsLog.id)).where(SmsLog.status.in_(["SENT", "DELIVERED"]))) or 0
    failed = db.scalar(select(func.count(SmsLog.id)).where(SmsLog.status == "FAILED")) or 0
    pending = db.scalar(select(func.count(SmsLog.id)).where(SmsLog.status.in_(["PENDING", "DISPATCHED"]))) or 0
    monthly = db.scalar(select(func.count(SmsLog.id)).where(SmsLog.created_at >= month_start)) or 0
    return SmsStatsResponse(total_sent=total, successful_requests=successful, failed_requests=failed, pending_messages=pending, usage_this_month=monthly)


@router.get("/provider-status", response_model=SmsProviderStatusResponse)
def provider_status(_: AdminUser, settings: AppSettings) -> SmsProviderStatusResponse:
    configured = bool(settings.textbee_api_key and settings.textbee_device_id)
    if settings.sms_provider != "textbee" or not settings.sms_enabled:
        return SmsProviderStatusResponse(provider=settings.sms_provider, enabled=settings.sms_enabled, configured=configured, connected=None, device=None, stats=None, error=None)
    if not configured:
        return SmsProviderStatusResponse(provider="textbee", enabled=True, configured=False, connected=False, device=None, stats=None, error="TextBee API key and device ID are not configured")
    try:
        status = TextBeeProvider(settings).test_connection()
        return SmsProviderStatusResponse(provider="textbee", enabled=True, configured=True, connected=status["connected"], device=status["device"], stats=status["stats"], error=None)
    except SmsError as error:
        return SmsProviderStatusResponse(provider="textbee", enabled=True, configured=True, connected=False, device=None, stats=None, error=str(error))


@router.patch("/settings")
def patch_sms_settings(payload: SmsSettingsPatch, _: AdminUser, settings: AppSettings) -> dict[str, bool]:
    settings.sms_enabled = payload.enabled
    return {"enabled": settings.sms_enabled}


@router.post("/test", response_model=SmsLogResponse, status_code=201)
def send_test_sms(payload: SmsTestRequest, db: DbSession, admin: AdminUser, settings: AppSettings) -> SmsLogResponse:
    try:
        return _log_response(send_sms(db, settings, recipient=payload.phone_number, message=payload.message, user_id=admin.id))
    except SmsError as error:
        status_code = error.status_code if error.status_code in {400, 401, 429, 503} else 502
        raise HTTPException(status_code=status_code, detail=str(error)) from error


@router.get("/logs", response_model=list[SmsLogResponse])
def sms_logs(db: DbSession, _: AdminUser, limit: int = Query(default=50, ge=1, le=100)) -> list[SmsLogResponse]:
    return [_log_response(item) for item in db.scalars(select(SmsLog).order_by(SmsLog.created_at.desc()).limit(limit)).all()]


@router.get("/logs/{log_id}/status", response_model=SmsLogResponse)
def refresh_sms_status(log_id: UUID, db: DbSession, _: AdminUser, settings: AppSettings) -> SmsLogResponse:
    log = db.get(SmsLog, log_id)
    if log is None:
        raise HTTPException(status_code=404, detail="SMS log not found")
    if not log.provider_message_id or settings.sms_provider != "textbee":
        return _log_response(log)
    try:
        data = TextBeeProvider(settings).get_sms_status(log.provider_message_id)
        batch = data.get("batch", {})
        status_name = batch.get("status", "unknown").upper()
        if status_name in {"PENDING", "PROCESSING"}:
            log.status = "PENDING"
        elif status_name == "COMPLETED":
            log.status = "DELIVERED" if batch.get("deliveredCount", 0) else "SENT"
        elif status_name == "FAILED":
            log.status = "FAILED"
        else:
            log.status = "UNKNOWN"
        db.commit()
        db.refresh(log)
    except SmsError as error:
        log.error_message = str(error)
        db.commit()
    return _log_response(log)
