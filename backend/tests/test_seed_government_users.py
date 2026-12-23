import pytest
from sqlalchemy import select

from app.models import CustomerProfile, Permission, Role, User
from app.security import hash_password, verify_password
from scripts.seed_government_users import (
    SAMPLE_ACCOUNTS,
    SeedSafetyError,
    SeedSettings,
    inspect_seed_plan,
    seed_in_transaction,
    validate_development_target,
)


def seed_roles(db_session) -> None:
    roles = []
    permissions_by_key = {}
    for account in SAMPLE_ACCOUNTS:
        permissions = []
        for key in account.required_permissions:
            if key not in permissions_by_key:
                permissions_by_key[key] = Permission(
                    key=key,
                    module=key.rsplit(".", 1)[0],
                    action=key.rsplit(".", 1)[1],
                    label=key,
                )
            permissions.append(permissions_by_key[key])
        roles.append(
            Role(
                name=account.role_name,
                scope="GOVERNMENT",
                is_active=True,
                is_super_admin=account.requires_super_admin,
                permissions=permissions,
            )
        )
    db_session.add_all([*permissions_by_key.values(), *roles])
    db_session.commit()


def sample_payloads(db_session) -> dict:
    role_ids, pending, skipped = inspect_seed_plan(db_session)
    assert skipped == 0
    passwords = (
        "Seed-admin-passphrase-47",
        "Seed-officer-passphrase-49",
        "Seed-data-entry-phrase-51",
    )
    from app.schemas import GovernmentStaffCreate

    payloads = {
        account.username: GovernmentStaffCreate(
            full_name=account.full_name,
            email=account.email,
            phone_number=account.phone_number,
            username=account.username,
            password=password,
            confirm_password=password,
            role_id=role_ids[account.role_name],
        )
        for account, password in zip(pending, passwords, strict=True)
    }
    db_session.commit()
    return payloads


def test_seed_requires_development_and_exact_neon_endpoint() -> None:
    development_settings = SeedSettings(
        _env_file=None,
        database_url="postgresql+psycopg://user:password@ep-dev.neon.tech/db?sslmode=require",
        app_environment="development",
    )

    validate_development_target(development_settings, "ep-dev.neon.tech")

    with pytest.raises(SeedSafetyError):
        validate_development_target(development_settings, "ep-other.neon.tech")
    production_settings = SeedSettings(
        _env_file=None,
        database_url="postgresql+psycopg://user:password@ep-dev.neon.tech/db?sslmode=require",
        app_environment="production",
    )
    with pytest.raises(SeedSafetyError):
        validate_development_target(production_settings, "ep-dev.neon.tech")


def test_seed_creates_synthetic_users_once_and_hashes_passwords(db_session) -> None:
    seed_roles(db_session)
    payloads = sample_payloads(db_session)

    with db_session.begin():
        created, skipped = seed_in_transaction(
            db_session,
            payloads,
            allow_super_admin=True,
        )

    assert (created, skipped) == (3, 0)
    users = db_session.scalars(select(User).order_by(User.username)).all()
    assert len(users) == 3
    assert all(user.staff_profile is not None for user in users)
    assert all(user.password_hash not in {payload.password for payload in payloads.values()} for user in users)
    assert all(
        verify_password(payloads[user.username].password, user.password_hash)
        for user in users
    )
    assert {
        role.name
        for user in users
        for role in user.roles
    } == {
        "ADMIN_GOVERNMENT",
        "Product Approval Officer",
        "Batch & Product Creator",
    }
    db_session.commit()

    with db_session.begin():
        created_again, skipped_again = seed_in_transaction(
            db_session,
            payloads,
            allow_super_admin=True,
        )
    assert (created_again, skipped_again) == (0, 3)
    assert db_session.scalar(select(User.id).where(User.username == "sample.gov.admin"))


def test_seed_rolls_back_when_super_admin_opt_in_is_missing(db_session) -> None:
    seed_roles(db_session)
    payloads = sample_payloads(db_session)

    try:
        with db_session.begin():
            seed_in_transaction(
                db_session,
                payloads,
                allow_super_admin=False,
            )
    except SeedSafetyError:
        pass
    else:
        raise AssertionError("Super Admin sample must require explicit opt-in.")

    assert db_session.scalar(select(User.id)) is None


def test_seed_skips_sample_when_customer_contact_already_exists(db_session) -> None:
    seed_roles(db_session)
    sample = SAMPLE_ACCOUNTS[0]
    customer_role = Role(name="CUSTOMER", scope="CUSTOMER", is_active=True)
    db_session.add(
        User(
            username="existing-customer",
            password_hash=hash_password("Existing-customer-passphrase-47"),
            roles=[customer_role],
            customer_profile=CustomerProfile(
                display_name="Existing test customer",
                email=sample.email,
                phone_number=sample.phone_number,
            ),
        )
    )
    db_session.commit()

    _, pending, skipped = inspect_seed_plan(db_session)

    assert skipped == 1
    assert {account.username for account in pending} == {
        "sample.gov.officer",
        "sample.gov.data-entry",
    }
