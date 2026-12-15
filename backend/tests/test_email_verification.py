from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import select

from app.api.v1 import customers
from app.config import Settings
from app.email_service import EmailDeliveryError, send_verification_email
from app.models import AuthSession, CustomerProfile, EmailVerificationChallenge

PASSWORD = "Strong-customer-password-41"


def test_resend_email_uses_sdk_html_template_and_inline_logo(monkeypatch) -> None:
    captured = {}

    def capture_send(params):
        captured.update(params)
        return {"id": "test-email-id"}

    monkeypatch.setattr("app.email_service.resend.Emails.send", staticmethod(capture_send))
    settings = Settings(
        database_url="postgresql+psycopg://test:test@127.0.0.1:3030/test",
        jwt_secret_key="unit-test-email-signing-key-with-at-least-32-characters",
        app_environment="test",
        resend_api_key="re_test_key_not_for_delivery",
        resend_from_email="onboarding@resend.dev",
    )

    send_verification_email("customer@example.test", "004219", settings)

    assert captured["from"] == "onboarding@resend.dev"
    assert captured["to"] == ["customer@example.test"]
    assert captured["subject"] == "Verify Your HUBIYE PRO Email Address"
    assert "Verify Your Email Address" in captured["html"]
    assert "004219" in captured["html"]
    assert "10 minutes" in captured["html"]
    assert 'src="cid:hubiye-pro-logo"' in captured["html"]
    assert captured["attachments"][0]["content_id"] == "hubiye-pro-logo"
    assert captured["attachments"][0]["content_type"] == "image/png"


def registration_payload(email: str | None = None, phone: str | None = None) -> dict[str, object]:
    return {
        "full_name": "Email Verification Test",
        "email": email or f"{uuid4().hex[:12]}@example.test",
        "phone_number": phone or f"+25261{uuid4().int % 10**7:07d}",
        "password": PASSWORD,
        "confirm_password": PASSWORD,
        "terms_accepted": True,
        "privacy_accepted": True,
    }


def register(client, payload: dict[str, object] | None = None):
    body = payload or registration_payload()
    response = client.post("/api/v1/auth/customer/register", json=body)
    assert response.status_code == 202
    return body, response.json()


def verify(client, email: str, code: str):
    return client.post(
        "/api/v1/auth/customer/email-verification/verify",
        json={"email": email, "otp_code": code},
    )


def test_registration_stays_unverified_until_valid_code_and_code_is_single_use(
    client, db_session
) -> None:
    payload, response = register(client)
    email = str(payload["email"])
    code = client.test_email_outbox[email][-1]
    profile = db_session.scalar(select(CustomerProfile).where(CustomerProfile.email == email))

    assert response["resend_after_seconds"] == 60
    assert "access_token" not in response
    assert profile is not None and profile.email_verified_at is None
    assert code.isdigit() and len(code) == 6
    challenge = db_session.scalar(
        select(EmailVerificationChallenge).where(EmailVerificationChallenge.user_id == profile.user_id)
    )
    assert challenge is not None
    assert challenge.otp_hash != code
    assert challenge.expires_at - challenge.created_at == timedelta(minutes=10)
    assert db_session.scalar(
        select(AuthSession).where(AuthSession.user_id == profile.user_id)
    ) is None

    before_verify_login = client.post(
        "/api/v1/auth/customer/login",
        json={"identifier": email, "password": PASSWORD},
    )
    before_verify_username_login = client.post(
        "/api/v1/auth/customer/login",
        json={"identifier": profile.user.username, "password": PASSWORD},
    )
    verified = verify(client, email, code)
    after_verify_login = client.post(
        "/api/v1/auth/customer/login",
        json={"identifier": email, "password": PASSWORD},
    )
    reused = verify(client, email, code)

    db_session.refresh(profile)
    assert before_verify_login.status_code == 403
    assert before_verify_username_login.status_code == 403
    assert verified.status_code == 200
    assert profile.email_verified_at is not None
    assert after_verify_login.status_code == 200
    assert reused.status_code == 400


def test_invalid_codes_are_limited_and_challenge_is_consumed(client, db_session) -> None:
    payload, _ = register(client)
    email = str(payload["email"])
    code = client.test_email_outbox[email][-1]
    wrong_code = "000000" if code != "000000" else "000001"
    profile = db_session.scalar(select(CustomerProfile).where(CustomerProfile.email == email))

    responses = [verify(client, email, wrong_code) for _ in range(5)]
    correct_after_limit = verify(client, email, code)
    challenge = db_session.scalar(
        select(EmailVerificationChallenge).where(EmailVerificationChallenge.user_id == profile.user_id)
    )

    assert all(response.status_code == 400 for response in responses)
    assert correct_after_limit.status_code == 400
    assert challenge is not None and challenge.attempt_count == 5
    assert challenge.consumed_at is not None
    assert profile.email_verified_at is None


def test_expired_code_is_rejected_and_consumed(client, db_session) -> None:
    payload, _ = register(client)
    email = str(payload["email"])
    code = client.test_email_outbox[email][-1]
    profile = db_session.scalar(select(CustomerProfile).where(CustomerProfile.email == email))
    challenge = db_session.scalar(
        select(EmailVerificationChallenge).where(EmailVerificationChallenge.user_id == profile.user_id)
    )
    challenge.expires_at = datetime.now(UTC) - timedelta(seconds=1)
    db_session.commit()

    response = verify(client, email, code)

    db_session.refresh(profile)
    db_session.refresh(challenge)
    assert response.status_code == 400
    assert challenge.consumed_at is not None
    assert profile.email_verified_at is None


def test_resend_cooldown_and_generic_unknown_or_verified_responses(client, db_session) -> None:
    payload, first_response = register(client)
    email = str(payload["email"])
    outbox = client.test_email_outbox[email]
    immediate = client.post(
        "/api/v1/auth/customer/email-verification/resend",
        json={"email": email},
    )
    profile = db_session.scalar(select(CustomerProfile).where(CustomerProfile.email == email))
    challenge = db_session.scalar(
        select(EmailVerificationChallenge).where(EmailVerificationChallenge.user_id == profile.user_id)
    )
    challenge.created_at = datetime.now(UTC) - timedelta(seconds=61)
    db_session.commit()
    after_cooldown = client.post(
        "/api/v1/auth/customer/email-verification/resend",
        json={"email": email},
    )
    unknown = client.post(
        "/api/v1/auth/customer/email-verification/resend",
        json={"email": "unknown@example.test"},
    )
    verified = verify(client, email, outbox[-1])
    already_verified = client.post(
        "/api/v1/auth/customer/email-verification/resend",
        json={"email": email},
    )

    assert immediate.status_code == 202
    assert len(outbox) == 2
    assert after_cooldown.status_code == 202
    assert unknown.status_code == already_verified.status_code == 202
    assert unknown.json() == already_verified.json() == first_response
    assert verified.status_code == 200
    assert len(outbox) == 2


def test_failed_resend_delivery_does_not_verify_or_create_login_session(
    client, db_session, monkeypatch
) -> None:
    def fail_delivery(_email, _code, _settings):
        raise EmailDeliveryError("Email verification is temporarily unavailable")

    monkeypatch.setattr(customers, "send_verification_email", fail_delivery)
    payload, response = register(client)
    email = str(payload["email"])
    profile = db_session.scalar(select(CustomerProfile).where(CustomerProfile.email == email))
    challenge = db_session.scalar(
        select(EmailVerificationChallenge).where(EmailVerificationChallenge.user_id == profile.user_id)
    )
    login = client.post(
        "/api/v1/auth/customer/login",
        json={"identifier": email, "password": PASSWORD},
    )

    assert response["message"]
    assert profile.email_verified_at is None
    assert challenge is not None and challenge.consumed_at is not None
    assert login.status_code == 403


def test_email_otp_status_matches_feature_flag(client, test_settings) -> None:
    test_settings.email_otp_enabled = False
    disabled = client.get("/api/v1/auth/customer/email-verification/status")

    test_settings.email_otp_enabled = True
    enabled = client.get("/api/v1/auth/customer/email-verification/status")

    assert disabled.status_code == enabled.status_code == 200
    assert disabled.json() == {"enabled": False}
    assert enabled.json() == {"enabled": True}


def test_registration_and_customer_login_work_when_email_otp_is_disabled(
    client, db_session, test_settings, monkeypatch
) -> None:
    test_settings.email_otp_enabled = False
    email_calls = []
    monkeypatch.setattr(
        customers,
        "send_verification_email",
        lambda *args: email_calls.append(args),
    )
    payload = registration_payload()

    registration = client.post("/api/v1/auth/customer/register", json=payload)
    profile = db_session.scalar(
        select(CustomerProfile).where(CustomerProfile.email == payload["email"])
    )
    login = client.post(
        "/api/v1/auth/customer/login",
        json={"identifier": payload["email"], "password": PASSWORD},
    )
    dashboard = client.get(
        "/api/v1/customer/dashboard",
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
    )
    customer_admin_access = client.get(
        "/api/v1/admin/me",
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
    )
    logout = client.post(
        "/api/v1/auth/customer/logout",
        headers={"Authorization": f"Bearer {login.json()['access_token']}"},
    )
    relogin = client.post(
        "/api/v1/auth/customer/login",
        json={"identifier": payload["email"], "password": PASSWORD},
    )
    resend = client.post(
        "/api/v1/auth/customer/email-verification/resend",
        json={"email": payload["email"]},
    )

    assert registration.status_code == 202
    assert "access_token" in registration.json()
    assert registration.cookies.get("hubiye_customer_refresh")
    assert profile is not None and profile.email_verified_at is None
    assert profile.user.password_hash != PASSWORD
    assert login.status_code == 200
    assert dashboard.status_code == 200
    assert customer_admin_access.status_code == 403
    assert logout.status_code == 204
    assert relogin.status_code == 200
    assert resend.status_code == 202
    assert resend.json()["verification_required"] is False
    assert email_calls == []
    assert client.test_email_outbox.get(str(payload["email"])) is None


def test_existing_unverified_customer_can_log_in_after_disabling_email_otp(
    client, test_settings
) -> None:
    test_settings.email_otp_enabled = True
    payload, _ = register(client)
    test_settings.email_otp_enabled = False

    login = client.post(
        "/api/v1/auth/customer/login",
        json={"identifier": payload["email"], "password": PASSWORD},
    )

    assert login.status_code == 200
    assert "access_token" in login.json()

