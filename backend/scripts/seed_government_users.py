"""Seed synthetic Government Staff accounts in a confirmed Neon development branch.

Run from the backend directory with --apply, --allow-super-admin, and the exact
development Neon endpoint hostname. Passwords are prompted without echo and only
their application-generated hashes are persisted.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import dataclass
from getpass import getpass
from typing import Literal
from uuid import UUID

from pydantic import ValidationError
from sqlalchemy import create_engine, func, or_, select
from sqlalchemy.engine import make_url
from sqlalchemy.exc import ArgumentError, SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.config import DatabaseSettings
from app.models import AuditLog, CustomerProfile, Role, StaffProfile, User
from app.schemas import GovernmentStaffCreate
from app.security import hash_password, is_common_password


@dataclass(frozen=True)
class SampleAccount:
    label: str
    full_name: str
    email: str
    phone_number: str
    username: str
    role_name: str
    required_permissions: frozenset[str] = frozenset()
    requires_super_admin: bool = False


SAMPLE_ACCOUNTS = (
    SampleAccount(
        label="Government Administrator",
        full_name="Sample Government Administrator",
        email="government-admin@sample.invalid",
        phone_number="+999000000101",
        username="sample.gov.admin",
        role_name="ADMIN_GOVERNMENT",
        requires_super_admin=True,
    ),
    SampleAccount(
        label="Government Officer",
        full_name="Sample Government Officer",
        email="government-officer@sample.invalid",
        phone_number="+999000000102",
        username="sample.gov.officer",
        role_name="Product Approval Officer",
        required_permissions=frozenset(
            {
                "product_approval.view",
                "product_approval.approve",
                "product_approval.reject",
                "product_approval.suspend",
                "product_management.view",
                "batch_management.view",
            }
        ),
    ),
    SampleAccount(
        label="Government Data Entry Staff",
        full_name="Sample Government Data Entry",
        email="government-data-entry@sample.invalid",
        phone_number="+999000000103",
        username="sample.gov.data-entry",
        role_name="Batch & Product Creator",
        required_permissions=frozenset(
            {
                "batch_management.view",
                "batch_management.create",
                "batch_management.edit",
                "product_management.view",
                "product_management.create",
                "product_management.edit",
            }
        ),
    ),
)


class SeedSafetyError(Exception):
    """Raised when the requested seed would violate a safety precondition."""


class SeedSettings(DatabaseSettings):
    app_environment: Literal["development", "test", "production"] = "production"


def validate_development_target(
    settings: SeedSettings,
    expected_neon_host: str,
) -> None:
    if settings.app_environment != "development":
        raise SeedSafetyError("APP_ENVIRONMENT must be development; no database was accessed.")

    expected_host = expected_neon_host.strip().rstrip(".").casefold()
    if not expected_host.endswith(".neon.tech"):
        raise SeedSafetyError("Provide the confirmed development Neon endpoint hostname.")

    try:
        configured_host = (make_url(settings.database_url).host or "").casefold()
    except (ArgumentError, TypeError, ValueError) as error:
        raise SeedSafetyError("DATABASE_URL is invalid; no database was accessed.") from error

    if configured_host != expected_host:
        raise SeedSafetyError(
            "DATABASE_URL does not match the confirmed development Neon endpoint; "
            "no database was accessed."
        )

    if settings.database_url and make_url(settings.database_url).query.get("sslmode", "").casefold() == "disable":
        raise SeedSafetyError("Neon TLS must not be disabled.")


def _normalized_phone_expression(column):
    normalized = column
    for character in ("+", " ", "-", "(", ")", ".", "\t"):
        normalized = func.replace(normalized, character, "")
    return normalized


def _load_roles(db: Session) -> dict[str, Role]:
    role_names = {account.role_name for account in SAMPLE_ACCOUNTS}
    roles = {
        role.name: role
        for role in db.scalars(
            select(Role)
            .options(selectinload(Role.permissions))
            .where(Role.name.in_(role_names))
        )
    }

    for account in SAMPLE_ACCOUNTS:
        role = roles.get(account.role_name)
        if role is None or not role.is_active or role.scope != "GOVERNMENT":
            raise SeedSafetyError(
                f"Required active Government role '{account.role_name}' is unavailable; "
                "no users were created."
            )
        if account.requires_super_admin:
            if not role.is_super_admin:
                raise SeedSafetyError(
                    "ADMIN_GOVERNMENT is not configured as the active Super Admin role."
                )
        else:
            if role.is_super_admin:
                raise SeedSafetyError(
                    f"Assignable role '{account.role_name}' unexpectedly has Super Admin access."
                )
            permission_keys = {permission.key for permission in role.permissions}
            if not account.required_permissions.issubset(permission_keys):
                raise SeedSafetyError(
                    f"Role '{account.role_name}' is missing required project permissions."
                )
    return roles


def _identity_exists(db: Session, account: SampleAccount) -> bool:
    if db.scalar(
        select(User.id).where(func.lower(User.username) == account.username)
    ) is not None:
        return True

    staff_contact = db.scalar(
        select(StaffProfile.id).where(
            or_(
                func.lower(StaffProfile.email) == account.email,
                StaffProfile.phone_number == account.phone_number,
            )
        )
    )
    if staff_contact is not None:
        return True

    customer_contact = db.scalar(
        select(CustomerProfile.id).where(
            or_(
                func.lower(CustomerProfile.email) == account.email,
                _normalized_phone_expression(CustomerProfile.phone_number)
                == account.phone_number.lstrip("+"),
            )
        )
    )
    return customer_contact is not None


def inspect_seed_plan(db: Session) -> tuple[dict[str, UUID], list[SampleAccount], int]:
    roles = _load_roles(db)
    pending = []
    skipped = 0
    for account in SAMPLE_ACCOUNTS:
        if _identity_exists(db, account):
            skipped += 1
        else:
            pending.append(account)
    role_ids = {name: role.id for name, role in roles.items()}
    return role_ids, pending, skipped


def _validated_payload(
    account: SampleAccount,
    role_id: UUID,
    password: str,
    confirmation: str,
) -> GovernmentStaffCreate:
    if len(password) < 12 or len(password) > 256 or is_common_password(password):
        raise SeedSafetyError("Passwords must be 12–256 characters and not common or guessable.")
    if password != confirmation:
        raise SeedSafetyError("Passwords do not match.")

    try:
        return GovernmentStaffCreate(
            full_name=account.full_name,
            email=account.email,
            phone_number=account.phone_number,
            username=account.username,
            password=password,
            confirm_password=confirmation,
            role_id=role_id,
            is_active=True,
        )
    except ValidationError as error:
        invalid_fields = sorted(
            {
                str(item["loc"][-1])
                for item in error.errors(include_input=False)
                if item.get("loc")
            }
        )
        raise SeedSafetyError(
            "A synthetic account failed the application schema validation"
            + (f" ({', '.join(invalid_fields)})." if invalid_fields else ".")
        ) from error


def prompt_passwords(
    pending: list[SampleAccount],
    role_ids: dict[str, UUID],
) -> dict[str, GovernmentStaffCreate]:
    payloads = {}
    seen_passwords = set()
    for account in pending:
        password = getpass(f"Password for {account.label} (12+ characters): ")
        confirmation = getpass("Confirm password: ")
        if password in seen_passwords:
            raise SeedSafetyError("Use a different password for each sample account.")
        payloads[account.username] = _validated_payload(
            account,
            role_ids[account.role_name],
            password,
            confirmation,
        )
        seen_passwords.add(password)
    return payloads


def seed_in_transaction(
    db: Session,
    payloads: dict[str, GovernmentStaffCreate],
    *,
    allow_super_admin: bool,
) -> tuple[int, int]:
    if not allow_super_admin:
        raise SeedSafetyError(
            "The administrator sample uses Super Admin access; pass --allow-super-admin "
            "only for the confirmed development database."
        )

    roles = _load_roles(db)
    created = 0
    skipped = 0
    for account in SAMPLE_ACCOUNTS:
        if _identity_exists(db, account):
            skipped += 1
            continue

        payload = payloads.get(account.username)
        role = roles[account.role_name]
        if payload is None or payload.role_id != role.id:
            raise SeedSafetyError(
                "The database changed after the seed preview; no users were created."
            )

        user = User(
            username=payload.username,
            password_hash=hash_password(payload.password),
            is_active=payload.is_active,
            roles=[role],
            staff_profile=StaffProfile(
                full_name=payload.full_name,
                email=payload.email,
                phone_number=payload.phone_number,
            ),
        )
        db.add(user)
        db.flush()
        db.add(
            AuditLog(
                actor_user_id=None,
                event_type="dev.government_staff.seeded",
                resource_type="User",
                resource_id=str(user.id),
                event_metadata={"username": user.username, "role": role.name},
            )
        )
        created += 1
    return created, skipped


def _configuration_fields(error: ValidationError) -> str:
    fields = sorted(
        {
            str(item["loc"][-1])
            for item in error.errors(include_input=False)
            if item.get("loc")
        }
    )
    return ", ".join(fields) or "backend settings"


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Seed synthetic Government Staff accounts")
    parser.add_argument(
        "--expected-neon-host",
        required=True,
        help="Exact Neon development endpoint hostname confirmed in the Neon Console",
    )
    parser.add_argument(
        "--allow-super-admin",
        action="store_true",
        help="Explicitly allow the Government Administrator sample to use Super Admin",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Required acknowledgement that this command will insert development users",
    )
    args = parser.parse_args(argv)
    if not args.apply:
        parser.error("No database changes are made without --apply.")
    if not args.allow_super_admin:
        parser.error("All three samples require --allow-super-admin.")

    try:
        settings = SeedSettings()
    except ValidationError as error:
        print(f"Backend configuration is invalid for: {_configuration_fields(error)}.")
        return 2

    try:
        validate_development_target(settings, args.expected_neon_host)
    except SeedSafetyError as error:
        print(f"Seed refused: {error}")
        return 2

    engine = None
    payloads: dict[str, GovernmentStaffCreate] = {}
    try:
        engine = create_engine(settings.database_url, pool_pre_ping=True)
        with Session(engine) as db:
            role_ids, pending, _ = inspect_seed_plan(db)

        if pending:
            payloads = prompt_passwords(pending, role_ids)

        with Session(engine) as db, db.begin():
            created, skipped = seed_in_transaction(
                db,
                payloads,
                allow_super_admin=args.allow_super_admin,
            )
        print(f"Government-user seed complete: created={created}, skipped={skipped}.")
        return 0
    except SeedSafetyError as error:
        print(f"Seed refused; no seed changes were committed: {error}")
        return 2
    except SQLAlchemyError as error:
        print(
            "Seed did not complete; the transaction was rolled back "
            f"({type(error).__name__})."
        )
        return 2
    finally:
        payloads.clear()
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
