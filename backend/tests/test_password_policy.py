from uuid import uuid4

import pytest
from pydantic import ValidationError, SecretStr

from app.cli import bootstrap_government_admin, create_admin
from app.schemas import AdminPasswordChangeRequest, GovernmentStaffCreate, GovernmentStaffUpdate
from app.security import admin_password_violations, validate_government_admin_password

VALID_ADMIN_PASSWORD = "Admin-Strong-8!"


@pytest.mark.parametrize(
    ("password", "missing_requirement"),
    [
        ("Aa1!", "at least 8 characters"),
        ("lowercase1!", "one uppercase English letter (A-Z)"),
        ("UPPERCASE1!", "one lowercase English letter (a-z)"),
        ("NoDigit!!", "one digit (0-9)"),
        ("NoSymbol1", "one special symbol"),
    ],
)
def test_government_admin_password_requires_each_character_rule(password, missing_requirement):
    assert missing_requirement in admin_password_violations(password)
    with pytest.raises(ValueError) as error:
        validate_government_admin_password(password)
    assert missing_requirement in str(error.value)


def test_government_admin_password_accepts_all_required_character_types():
    assert validate_government_admin_password(VALID_ADMIN_PASSWORD) == VALID_ADMIN_PASSWORD
    assert admin_password_violations(VALID_ADMIN_PASSWORD) == ()


def test_government_admin_password_rejects_common_and_overlong_values():
    assert "a password that is not common or easily guessed" in admin_password_violations("Password1!")
    assert "one special symbol" in admin_password_violations("AdminPass1é")
    assert "no more than 128 characters" in admin_password_violations(
        "Admin1!" + "x" * 122
    )


def test_admin_password_change_schema_applies_policy_to_new_password_only():
    request = AdminPasswordChangeRequest(
        current_password=SecretStr("legacy"),
        new_password=SecretStr(VALID_ADMIN_PASSWORD),
        confirm_password=SecretStr(VALID_ADMIN_PASSWORD),
    )
    assert request.new_password.get_secret_value() == VALID_ADMIN_PASSWORD

    with pytest.raises(ValidationError) as error:
        AdminPasswordChangeRequest(
            current_password=SecretStr("legacy"),
            new_password=SecretStr("admin-pass-8!"),
            confirm_password=SecretStr("admin-pass-8!"),
        )
    assert "uppercase English letter" in str(error.value)


def test_government_staff_create_and_update_schemas_apply_admin_policy():
    values = {
        "full_name": "Test Admin",
        "email": "admin@example.org",
        "phone_number": "+252634083927",
        "username": "test-admin",
        "password": VALID_ADMIN_PASSWORD,
        "confirm_password": VALID_ADMIN_PASSWORD,
        "role_id": uuid4(),
    }
    assert GovernmentStaffCreate(**values).password == VALID_ADMIN_PASSWORD
    assert GovernmentStaffUpdate(
        password=VALID_ADMIN_PASSWORD,
        confirm_password=VALID_ADMIN_PASSWORD,
    ).password == VALID_ADMIN_PASSWORD

    values["password"] = "NoDigit!!"
    values["confirm_password"] = "NoDigit!!"
    with pytest.raises(ValidationError) as create_error:
        GovernmentStaffCreate(**values)
    assert "digit (0-9)" in str(create_error.value)
    with pytest.raises(ValidationError) as update_error:
        GovernmentStaffUpdate(password="NoDigit!!", confirm_password="NoDigit!!")
    assert "digit (0-9)" in str(update_error.value)


def test_cli_rejects_invalid_admin_password_before_database_access(monkeypatch):
    prompts = iter(("NoDigit!!", "NoDigit!!"))
    monkeypatch.setattr("app.cli.getpass", lambda _prompt: next(prompts))

    with pytest.raises(SystemExit) as error:
        create_admin("test-admin")
    assert "digit (0-9)" in str(error.value)


def test_bootstrap_admin_uses_same_password_policy_without_database_access():
    with pytest.raises(SystemExit) as error:
        bootstrap_government_admin(
            None,
            password="NoDigit!!",
            role_name="ADMIN_GOVERNMENT",
        )
    assert "digit (0-9)" in str(error.value)
