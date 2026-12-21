from uuid import uuid4

from sqlalchemy import select

from app.models import (
    AuthSession,
    CustomerProfile,
    EmailVerificationChallenge,
    PhoneOtpChallenge,
    Role,
    User,
)
from app.security import hash_password, verify_password


def test_registration_hashes_chosen_password_and_logs_in_without_verification(
    client,
    db_session,
) -> None:
    email = f"{uuid4().hex[:12]}@example.org"
    phone = f"+25261{uuid4().int % 10**7:07d}"
    password = "  my own phrase  "
    response = client.post(
        "/api/v1/auth/customer/register",
        json={
            "full_name": "Direct Registration",
            "email": email,
            "phone_number": phone,
            "password": password,
            "confirm_password": password,
            "terms_accepted": True,
            "privacy_accepted": True,
        },
    )

    profile = db_session.scalar(
        select(CustomerProfile).where(CustomerProfile.email == email)
    )
    assert response.status_code == 201
    assert response.json()["access_token"]
    assert "password" not in response.json()
    assert "password_hash" not in response.json()
    assert profile is not None
    assert profile.email_verified_at is None
    assert profile.phone_verified_at is None
    assert profile.user.password_hash != password
    assert verify_password(password, profile.user.password_hash)
    assert db_session.scalar(
        select(AuthSession).where(AuthSession.user_id == profile.user_id)
    ) is not None
    assert db_session.scalar(
        select(EmailVerificationChallenge).where(
            EmailVerificationChallenge.user_id == profile.user_id
        )
    ) is None
    assert db_session.scalar(select(PhoneOtpChallenge)) is None

    email_login = client.post(
        "/api/v1/auth/customer/login",
        json={"identifier": email, "password": password},
    )
    phone_login = client.post(
        "/api/v1/auth/customer/login",
        json={"identifier": phone, "password": password},
    )
    assert email_login.status_code == 200
    assert phone_login.status_code == 200


def test_existing_unverified_customer_account_remains_usable(client, db_session) -> None:
    role = Role(name="CUSTOMER", scope="CUSTOMER")
    user = User(
        username=f"legacy-customer-{uuid4().hex[:8]}",
        password_hash=hash_password("existing customer phrase"),
        roles=[role],
        customer_profile=CustomerProfile(
            display_name="Existing Customer",
            email=f"{uuid4().hex[:12]}@example.org",
            phone_number=f"+25261{uuid4().int % 10**7:07d}",
            email_verified_at=None,
            phone_verified_at=None,
        ),
    )
    db_session.add(user)
    db_session.commit()

    login = client.post(
        "/api/v1/auth/customer/login",
        json={
            "identifier": user.customer_profile.email,
            "password": "existing customer phrase",
        },
    )

    assert login.status_code == 200
    assert login.json()["access_token"]


def test_customer_otp_and_reset_endpoints_are_not_registered(client) -> None:
    removed_routes = (
        ("/api/v1/auth/customer/email-verification/status", "GET"),
        ("/api/v1/auth/customer/email-verification/resend", "POST"),
        ("/api/v1/auth/customer/email-verification/verify", "POST"),
        ("/api/v1/auth/customer/password-reset/request", "POST"),
        ("/api/v1/auth/customer/password-reset/confirm", "POST"),
        ("/api/v1/auth/customer/otp", "POST"),
    )

    for path, method in removed_routes:
        response = client.request(method, path, json={})
        assert response.status_code == 404
