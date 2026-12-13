import argparse
from getpass import getpass

from sqlalchemy import select

from app.database import SessionLocal
from app.models import Role, User
from app.security import hash_password


def create_admin(username: str) -> None:
    normalized_username = username.strip().lower()
    if not 3 <= len(normalized_username) <= 64:
        raise SystemExit("Username must contain between 3 and 64 characters.")

    password = getpass("New administrator password (12+ characters): ")
    confirmation = getpass("Confirm password: ")
    if len(password) < 12:
        raise SystemExit("Password must contain at least 12 characters.")
    if password != confirmation:
        raise SystemExit("Passwords do not match.")

    with SessionLocal() as db:
        if db.scalar(select(User.id).where(User.username == normalized_username)) is not None:
            raise SystemExit("An account with that username already exists.")
        admin_role = db.scalar(select(Role).where(Role.name == "ADMIN_GOVERNMENT"))
        if admin_role is None:
            raise SystemExit("Government role is missing; apply database migrations first.")
        user = User(
            username=normalized_username,
            password_hash=hash_password(password),
            is_active=True,
            roles=[admin_role],
        )
        db.add(user)
        db.commit()
        print(f"Government administrator '{normalized_username}' created.")


def main() -> None:
    parser = argparse.ArgumentParser(description="HUBIYE PRO administration commands")
    subparsers = parser.add_subparsers(dest="command", required=True)
    create_admin_parser = subparsers.add_parser(
        "create-admin", help="Create a government administrator"
    )
    create_admin_parser.add_argument("--username", required=True)
    args = parser.parse_args()

    if args.command == "create-admin":
        create_admin(args.username)


if __name__ == "__main__":
    main()
