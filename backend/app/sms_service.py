from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from uuid import UUID

from sqlalchemy.orm import Session

from app.config import Settings
from app.models import SmsLog
from app.phone_numbers import normalize_public_phone_number

logger = logging.getLogger(__name__)
E164_RE = re.compile(r"^\+[1-9]\d{7,14}$")


class SmsError(Exception):
    def __init__(self, message: str, *, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


@dataclass(frozen=True)
class SmsSendResult:
    provider: str
    provider_message_id: str | None
    status: str
    message: str
    recipient_count: int


def normalize_phone_number(value: str, settings: Settings) -> str:
    if settings.sms_default_country_code == "252":
        try:
            return normalize_public_phone_number(value)
        except ValueError as error:
            raise SmsError(str(error)) from error

    raw = value.strip().replace(" ", "").replace("-", "").replace("(", "").replace(")", "")
    if raw.startswith("00"):
        raw = "+" + raw[2:]
    elif raw.startswith("0") and settings.sms_default_country_code:
        raw = f"+{settings.sms_default_country_code}{raw[1:]}"
    elif raw.isdigit():
        raw = f"+{settings.sms_default_country_code}{raw}"
    if not E164_RE.fullmatch(raw):
        raise SmsError("Enter a valid international phone number, for example +252…")
    return raw


def validate_phone_number(value: str) -> bool:
    return bool(E164_RE.fullmatch(value))


def _provider_error(status_code: int, body: str) -> SmsError:
    if status_code == 401:
        return SmsError("TextBee rejected the API key", status_code=401)
    if status_code == 429:
        return SmsError("TextBee rate or plan limit reached", status_code=429)
    if status_code == 400:
        return SmsError("TextBee rejected the SMS request", status_code=400)
    try:
        payload = json.loads(body)
        detail = payload.get("error") or payload.get("message")
    except json.JSONDecodeError:
        detail = None
    return SmsError(str(detail)[:300] if detail else "TextBee request failed", status_code=status_code)


class TextBeeProvider:
    name = "textbee"

    def __init__(self, settings: Settings):
        self.settings = settings

    @property
    def configured(self) -> bool:
        return bool(self.settings.textbee_api_key and self.settings.textbee_device_id)

    def _request(self, method: str, path: str, payload: dict | None = None) -> dict:
        if not self.settings.textbee_api_key:
            raise SmsError("TextBee API key is not configured")
        body = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = Request(
            f"{self.settings.textbee_base_url.rstrip('/')}/{path.lstrip('/')}",
            data=body,
            headers={
                "x-api-key": self.settings.textbee_api_key.get_secret_value(),
                "Content-Type": "application/json",
                "User-Agent": "Hubiye-Pro-SMS/1.0",
            },
            method=method,
        )
        try:
            with urlopen(request, timeout=15) as response:
                raw = response.read().decode("utf-8")
                return json.loads(raw) if raw else {}
        except HTTPError as error:
            body_text = error.read().decode("utf-8", errors="replace")
            raise _provider_error(error.code, body_text) from error
        except (URLError, TimeoutError, OSError, json.JSONDecodeError) as error:
            raise SmsError("TextBee could not be reached") from error

    def test_connection(self) -> dict:
        stats = self._request("GET", "/gateway/stats").get("data", {})
        devices = self._request("GET", "/gateway/devices").get("data", [])
        device = next((item for item in devices if item.get("_id") == self.settings.textbee_device_id), None)
        return {
            "connected": device is not None,
            "device": _device_health(device) if device else None,
            "stats": {
                "total_sent": stats.get("totalSentSMSCount", 0),
                "total_devices": stats.get("totalDeviceCount", 0),
            },
        }

    def send_sms(self, recipient: str, message: str) -> SmsSendResult:
        if not self.settings.textbee_device_id:
            raise SmsError("TextBee device is not configured")
        response = self._request(
            "POST",
            "/gateway/send-sms",
            {"recipients": [recipient], "message": message, "deviceId": self.settings.textbee_device_id},
        )
        data = response.get("data", {})
        if data.get("success") is not True or not data.get("smsBatchId"):
            raise SmsError("TextBee did not accept the SMS")
        return SmsSendResult("textbee", data["smsBatchId"], "PENDING", data.get("message", "SMS queued"), 1)

    def send_bulk_sms(self, messages: list[dict]) -> SmsSendResult:
        if not self.settings.textbee_device_id:
            raise SmsError("TextBee device is not configured")
        response = self._request(
            "POST",
            "/gateway/send-bulk-sms",
            {"deviceId": self.settings.textbee_device_id, "messages": messages},
        )
        data = response.get("data", {})
        if data.get("success") is not True or not data.get("smsBatchId"):
            raise SmsError("TextBee did not accept the bulk SMS")
        return SmsSendResult("textbee", data["smsBatchId"], "PENDING", data.get("message", "SMS queued"), data.get("recipientCount", 0))

    def get_sms_status(self, batch_id: str) -> dict:
        if not self.settings.textbee_device_id:
            raise SmsError("TextBee device is not configured")
        return self._request("GET", f"/gateway/devices/{self.settings.textbee_device_id}/sms-batch/{batch_id}").get("data", {})


def _device_health(device: dict | None) -> dict | None:
    if not device:
        return None
    return {
        "id": device.get("_id"),
        "name": device.get("name"),
        "enabled": device.get("enabled"),
        "last_heartbeat": device.get("lastHeartbeat"),
        "network_type": (device.get("networkInfo") or {}).get("networkType"),
        "sim_states": [item.get("serviceState") for item in (device.get("simInfo") or {}).get("sims", [])],
    }


def create_sms_log(db: Session, *, recipient: str, message: str, message_type: str, provider: str, language: str | None = None, user_id: UUID | None = None) -> SmsLog:
    log = SmsLog(
        recipient=recipient,
        message=message,
        message_type=message_type,
        provider=provider,
        language=language,
        user_id=user_id,
        status="PENDING",
    )
    db.add(log)
    db.flush()
    return log


def send_sms(db: Session, settings: Settings, *, recipient: str, message: str, message_type: str = "ADMIN_TEST", language: str | None = None, user_id: UUID | None = None) -> SmsLog:
    if not settings.sms_enabled or settings.sms_provider == "disabled":
        raise SmsError("SMS sending is disabled", status_code=503)
    if settings.sms_provider != "textbee":
        raise SmsError("Only the TextBee provider is enabled for this integration")
    if not message.strip() or len(message) > 1000:
        raise SmsError("Message must contain between 1 and 1000 characters")
    normalized = normalize_phone_number(recipient, settings)
    log = create_sms_log(db, recipient=normalized, message=message, message_type=message_type, provider=settings.sms_provider, language=language, user_id=user_id)
    try:
        result = TextBeeProvider(settings).send_sms(normalized, message)
        log.provider_message_id = result.provider_message_id
        log.status = result.status
    except SmsError as error:
        log.status = "FAILED"
        log.error_message = str(error)
        db.commit()
        raise
    db.commit()
    db.refresh(log)
    return log
