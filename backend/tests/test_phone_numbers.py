from uuid import uuid4

import pytest
from pydantic import ValidationError
from sqlalchemy import select

from app.models import CustomerProfile
from app.phone_numbers import normalize_public_phone_number
from app.schemas import CustomerLoginRequest, CustomerRegisterRequest
from app.sms_service import normalize_phone_number


@pytest.mark.parametrize(
    "value",
    [
        "634083927",
        "252634083927",
        "+252634083927",
        " 634 083-927 ",
        "+252 (634) 083-927",
    ],
)
def test_normalizes_supported_somali_phone_inputs(value):
    assert normalize_public_phone_number(value) == "+252634083927"


@pytest.mark.parametrize(
    "value",
    [
        "",
        "63408392",
        "6340839270",
        "25263408392",
        "+25263408392",
        "+252252634083927",
        "63408A927",
        "++252634083927",
        "634.083.927",
    ],
)
def test_rejects_invalid_or_malformed_public_phone_inputs(value):
    with pytest.raises(ValueError):
        normalize_public_phone_number(value)


def test_customer_schemas_store_canonical_e164_phone_numbers():
    registration = CustomerRegisterRequest(
        full_name="Phone Test",
        email="phone-test@example.org",
        phone_number="634083927",
        password="Customer-Password-41!",
        confirm_password="Customer-Password-41!",
        terms_accepted=True,
        privacy_accepted=True,
    )
    login = CustomerLoginRequest(
        phone_number="252634083927",
        password="customer password",
    )

    assert registration.phone_number == "+252634083927"
    assert login.phone_number == "+252634083927"


def test_customer_registration_stores_normalized_number_and_welcome_sms_uses_it(
    client,
    db_session,
    test_settings,
    monkeypatch,
):
    test_settings.sms_enabled = True
    sent_recipients = []

    def capture_sms(_db, _settings, *, recipient, **_kwargs):
        sent_recipients.append(recipient)

    monkeypatch.setattr("app.api.v1.customers.send_sms", capture_sms)
    email = f"phone-{uuid4().hex[:12]}@example.org"
    payload = {
        "full_name": "Phone Normalization Test",
        "email": email,
        "phone_number": "634 083-927",
        "password": "Customer-Password-41!",
        "confirm_password": "Customer-Password-41!",
        "terms_accepted": True,
        "privacy_accepted": True,
        "sms_notifications": True,
    }

    response = client.post("/api/v1/auth/customer/register", json=payload)
    profile = db_session.scalar(select(CustomerProfile).where(CustomerProfile.email == email))

    assert response.status_code == 201
    assert profile is not None
    assert profile.phone_number == "+252634083927"
    assert sent_recipients == ["+252634083927"]

    duplicate_payload = {
        **payload,
        "email": f"other-{uuid4().hex[:12]}@example.org",
        "phone_number": "252634083927",
    }
    duplicate_response = client.post("/api/v1/auth/customer/register", json=duplicate_payload)
    assert duplicate_response.status_code == 409


def test_sms_normalization_does_not_duplicate_somali_country_code(test_settings):
    test_settings.sms_default_country_code = "252"
    assert normalize_phone_number("634083927", test_settings) == "+252634083927"
    assert normalize_phone_number("252634083927", test_settings) == "+252634083927"
    assert normalize_phone_number("+252634083927", test_settings) == "+252634083927"
    assert normalize_phone_number("+252 (634) 083-927", test_settings) == "+252634083927"
