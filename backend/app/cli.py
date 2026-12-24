import argparse
import os
from getpass import getpass

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.config import get_settings
from app.database import SessionLocal
from app.models import AuditLog, Role, User
from app.security import hash_password, validate_government_admin_password


def create_admin(username: str) -> None:
    normalized_username = username.strip().lower()
    if not 3 <= len(normalized_username) <= 64:
        raise SystemExit("Username must contain between 3 and 64 characters.")

    password = getpass("New administrator password (8+ characters and mixed character types): ")
    confirmation = getpass("Confirm password: ")
    try:
        validate_government_admin_password(password)
    except ValueError as error:
        raise SystemExit(str(error)) from None
    if password != confirmation:
        raise SystemExit("Passwords do not match.")

    with SessionLocal() as db:
        if db.scalar(select(User.id).where(User.username == normalized_username)) is not None:
            raise SystemExit("An account with that username already exists.")
        admin_role = db.scalar(
            select(Role).where(
                Role.scope == "GOVERNMENT",
                Role.is_super_admin.is_(True),
                Role.is_active.is_(True),
            )
        )
        if admin_role is None:
            raise SystemExit(
                "Active Government Super Admin role is missing; no account was created."
            )
        user = User(
            username=normalized_username,
            password_hash=hash_password(password),
            is_active=True,
            roles=[admin_role],
        )
        db.add(user)
        db.commit()
        print(f"Government administrator '{normalized_username}' created.")


def bootstrap_government_admin(
    db: Session,
    *,
    password: str,
    role_name: str,
    allow_super_admin: bool = False,
) -> bool:
    username = "daahir"
    try:
        validate_government_admin_password(password)
    except ValueError as error:
        raise SystemExit(str(error)) from None

    existing_user = db.scalar(
        select(User)
        .options(selectinload(User.roles))
        .where(func.lower(User.username) == username)
    )
    if existing_user is not None:
        if not any(role.scope == "GOVERNMENT" for role in existing_user.roles):
            raise SystemExit("Username exists for a non-government account; no changes made.")
        return False

    normalized_role_name = role_name.strip().casefold()
    role = db.scalar(
        select(Role)
        .options(selectinload(Role.permissions))
        .where(func.lower(Role.name) == normalized_role_name)
    )
    if role is None:
        raise SystemExit("Configured Government Admin role does not exist; no account was created.")
    if role.scope != "GOVERNMENT" or not role.is_active:
        raise SystemExit(
            "Configured role must be active and Government-scoped."
        )
    if role.is_super_admin and not allow_super_admin:
        raise SystemExit(
            "Configured role is Super Admin; set BOOTSTRAP_GOV_ADMIN_ALLOW_SUPER_ADMIN=true "
            "only when this authority is explicitly approved."
        )
    if not role.is_super_admin and "dashboard.view" not in {
        permission.key for permission in role.permissions
    }:
        raise SystemExit("Configured Government Admin role must include dashboard.view.")

    user = User(
        username=username,
        password_hash=hash_password(password),
        is_active=True,
        must_change_password=True,
        roles=[role],
    )
    db.add(user)
    db.flush()
    db.add(
        AuditLog(
            actor_user_id=None,
            event_type="auth.bootstrap_admin_created",
            event_metadata={"username": username, "role": role.name},
        )
    )
    db.commit()
    return True


def main() -> None:
    parser = argparse.ArgumentParser(description="HUBIYE PRO administration commands")
    subparsers = parser.add_subparsers(dest="command", required=True)
    create_admin_parser = subparsers.add_parser(
        "create-admin", help="Create a government administrator"
    )
    create_admin_parser.add_argument("--username", required=True)
    subparsers.add_parser(
        "bootstrap-gov-admin",
        help="Create the temporary Daahir account from environment credentials",
    )
    args = parser.parse_args()

    if args.command == "create-admin":
        create_admin(args.username)
    elif args.command == "bootstrap-gov-admin":
        settings = get_settings()
        if settings.bootstrap_gov_admin_password is None:
            raise SystemExit("Set BOOTSTRAP_GOV_ADMIN_PASSWORD in the secure environment first.")
        password = settings.bootstrap_gov_admin_password.get_secret_value()
        try:
            with SessionLocal() as db:
                created = bootstrap_government_admin(
                    db,
                    password=password,
                    role_name=settings.bootstrap_gov_admin_role_name,
                    allow_super_admin=settings.bootstrap_gov_admin_allow_super_admin,
                )
        finally:
            os.environ.pop("BOOTSTRAP_GOV_ADMIN_PASSWORD", None)
            password = ""
        if created:
            print("Temporary Government Admin 'daahir' created; require first-login password change.")
        else:
            print("Government Admin 'daahir' already exists; no account changes made.")
        print("Remove BOOTSTRAP_GOV_ADMIN_PASSWORD from the secret environment now.")


if __name__ == "__main__":
    main()
