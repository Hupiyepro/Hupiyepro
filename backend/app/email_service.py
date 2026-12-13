from __future__ import annotations

import base64
import logging
from importlib.resources import files

import resend
from resend.exceptions import ResendError

from app.config import Settings

logger = logging.getLogger(__name__)
LOGO_CONTENT_ID = "hubiye-pro-logo"
LOGO_ASSET = "hubiye-pro-logo-dark-transparent.png"


class EmailDeliveryError(Exception):
    """Raised when Resend cannot accept a verification email."""


def _verification_html(otp_code: str) -> str:
    return f"""<!doctype html>
<html lang="en">
  <head><meta charset="utf-8"><meta name="viewport" content="width=device-width"></head>
  <body style="margin:0;padding:32px 12px;background:#f4f8f5;font-family:Arial,Helvetica,sans-serif;color:#14231a;">
    <table role="presentation" cellpadding="0" cellspacing="0" width="100%" style="max-width:560px;margin:0 auto;background:#ffffff;border:1px solid #e0e9e2;border-radius:16px;">
      <tr><td style="padding:28px 32px 8px;text-align:center;">
        <img src="cid:{LOGO_CONTENT_ID}" width="176" alt="HUBIYE PRO" style="display:block;width:176px;max-width:100%;height:auto;margin:0 auto;">
      </td></tr>
      <tr><td style="padding:20px 32px 32px;">
        <p style="margin:0 0 8px;color:#03440f;font-size:12px;font-weight:700;letter-spacing:1.2px;text-align:center;">CUSTOMER ACCOUNT SECURITY</p>
        <h1 style="margin:0 0 16px;font-size:25px;line-height:1.25;text-align:center;color:#14231a;">Verify Your Email Address</h1>
        <p style="margin:0 0 22px;font-size:15px;line-height:1.6;text-align:center;color:#526258;">Enter this verification code to finish creating your HUBIYE PRO customer account.</p>
        <div style="margin:0 auto 22px;padding:18px 12px;border:1px solid #dbe8de;border-radius:12px;background:#f7fbf8;text-align:center;color:#03440f;font-size:32px;font-weight:700;letter-spacing:8px;">{otp_code}</div>
        <p style="margin:0 0 12px;font-size:14px;line-height:1.6;color:#526258;">This code expires in <strong>10 minutes</strong>. Do not share it with anyone.</p>
        <p style="margin:0;font-size:13px;line-height:1.6;color:#718078;">If you did not register for HUBIYE PRO, you can ignore this email. No account will be verified without the code.</p>
      </td></tr>
    </table>
  </body>
</html>"""


def send_verification_email(email: str, otp_code: str, settings: Settings) -> None:
    if settings.resend_api_key is None:
        raise EmailDeliveryError("Email verification is temporarily unavailable")

    try:
        logo_bytes = files("app").joinpath("assets", LOGO_ASSET).read_bytes()
        resend.api_key = settings.resend_api_key.get_secret_value()
        params = {
            "from": settings.resend_from_email,
            "to": [email],
            "subject": "Verify Your HUBIYE PRO Email Address",
            "html": _verification_html(otp_code),
            "attachments": [
                {
                    "filename": LOGO_ASSET,
                    "content": base64.b64encode(logo_bytes).decode("ascii"),
                    "content_type": "image/png",
                    "content_id": LOGO_CONTENT_ID,
                }
            ],
        }
        resend.Emails.send(params)
    except (OSError, ResendError, ValueError) as error:
        logger.warning(
            "Resend could not deliver a customer verification email (%s)",
            type(error).__name__,
        )
        raise EmailDeliveryError("Email verification is temporarily unavailable") from None
