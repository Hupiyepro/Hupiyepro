from app.sms_service import normalize_phone_number, validate_phone_number


def test_phone_normalization_uses_default_country_code(test_settings):
    test_settings.sms_default_country_code = "252"
    assert normalize_phone_number("0612345678", test_settings) == "+252612345678"
    assert normalize_phone_number("+252 61-234-5678", test_settings) == "+252612345678"


def test_phone_validation_rejects_non_e164_values():
    assert validate_phone_number("+252612345678") is True
    assert validate_phone_number("0612345678") is False
    assert validate_phone_number("MYBANK") is False


def test_sms_management_routes_are_removed(client):
    removed_routes = (
        ("GET", "/api/v1/admin/sms/stats"),
        ("GET", "/api/v1/admin/sms/provider-status"),
        ("PATCH", "/api/v1/admin/sms/settings"),
        ("POST", "/api/v1/admin/sms/test"),
        ("GET", "/api/v1/admin/sms/logs"),
        ("GET", "/api/v1/admin/sms/logs/00000000-0000-0000-0000-000000000000/status"),
    )
    for method, path in removed_routes:
        assert client.request(method, path, json={}).status_code == 404
