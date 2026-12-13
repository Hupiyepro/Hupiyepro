from sqlalchemy import select

from app.models import Role, User
from app.security import hash_password
from app.sms_service import normalize_phone_number, validate_phone_number


def test_phone_normalization_uses_default_country_code(test_settings):
    test_settings.sms_default_country_code = "252"
    assert normalize_phone_number("0612345678", test_settings) == "+252612345678"
    assert normalize_phone_number("+252 61-234-5678", test_settings) == "+252612345678"


def test_phone_validation_rejects_non_e164_values():
    assert validate_phone_number("+252612345678") is True
    assert validate_phone_number("0612345678") is False
    assert validate_phone_number("MYBANK") is False


def test_sms_admin_routes_require_government_auth(client):
    assert client.get("/api/v1/admin/sms/stats").status_code == 401
    assert client.get("/api/v1/admin/sms/provider-status").status_code == 401
    assert client.post(
        "/api/v1/admin/sms/test",
        json={"phone_number": "+252612345678", "message": "test"},
    ).status_code == 401


def test_sms_dashboard_endpoints_return_provider_status_for_admin(client, db_session):
    role = db_session.scalar(select(Role).where(Role.name == "ADMIN_GOVERNMENT"))
    if role is None:
        role = Role(name="ADMIN_GOVERNMENT")
        db_session.add(role)
    admin = User(
        username="sms-dashboard-test-admin",
        password_hash=hash_password("SMS-dashboard-test-password-41"),
        roles=[role],
    )
    db_session.add(admin)
    db_session.commit()

    login = client.post(
        "/api/v1/auth/login",
        json={"username": admin.username, "password": "SMS-dashboard-test-password-41"},
    )
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}

    stats = client.get("/api/v1/admin/sms/stats", headers=headers)
    provider = client.get("/api/v1/admin/sms/provider-status", headers=headers)
    logs = client.get("/api/v1/admin/sms/logs", headers=headers)

    assert stats.status_code == 200
    assert stats.json() == {
        "total_sent": 0,
        "successful_requests": 0,
        "failed_requests": 0,
        "pending_messages": 0,
        "usage_this_month": 0,
    }
    assert provider.status_code == 200
    assert provider.json() == {
        "provider": "mock",
        "enabled": False,
        "configured": False,
        "connected": None,
        "device": None,
        "stats": None,
        "error": None,
    }
    assert logs.status_code == 200
    assert logs.json() == []

    disabled_send = client.post(
        "/api/v1/admin/sms/test",
        headers=headers,
        json={"phone_number": "+252612345678", "message": "HUBIYE Phase 1 test"},
    )
    assert disabled_send.status_code == 503
    assert disabled_send.json() == {"detail": "SMS sending is disabled"}
    assert client.get("/api/v1/admin/sms/logs", headers=headers).json() == []
