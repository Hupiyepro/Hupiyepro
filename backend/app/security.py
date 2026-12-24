import hashlib
import re
import secrets
import string
from datetime import UTC, datetime, timedelta
from uuid import UUID

import jwt
from pwdlib import PasswordHash

from app.config import Settings

password_hasher = PasswordHash.recommended()
_DUMMY_PASSWORD_HASH = password_hasher.hash("not-a-real-hubiye-account-password")
_COMMON_PASSWORDS = {
    "12345678",
    "123456789",
    "abc123",
    "admin",
    "admin123",
    "dragon",
    "football",
    "letmein",
    "monkey",
    "password",
    "password1",
    "password123",
    "princess",
    "qwerty",
    "qwerty123",
    "secret",
    "somalia",
    "sunshine",
    "welcome",
    "welcome1",
}
_COMMON_PASSWORD_TRANSLATION = str.maketrans({"@": "a", "$": "s", "0": "o", "5": "s"})


def is_common_password(password: str) -> bool:
    if not password.strip():
        return True
    normalized = re.sub(
        r"[^a-z0-9]",
        "",
        password.casefold().translate(_COMMON_PASSWORD_TRANSLATION),
    )
    return (
        normalized in _COMMON_PASSWORDS
        or (len(normalized) >= 8 and len(set(normalized)) == 1)
        or normalized in {"abcdefgh", "qwertyuiop", "987654321", "87654321"}
    )


def admin_password_violations(password: str) -> tuple[str, ...]:
    """Return policy failures for Government Admin passwords without exposing the value."""
    violations = []
    if len(password) < 8:
        violations.append("at least 8 characters")
    if not re.search(r"[A-Z]", password):
        violations.append("one uppercase English letter (A-Z)")
    if not re.search(r"[a-z]", password):
        violations.append("one lowercase English letter (a-z)")
    if not re.search(r"[0-9]", password):
        violations.append("one digit (0-9)")
    if not any(character in string.punctuation for character in password):
        violations.append("one special symbol")
    if len(password) > 128:
        violations.append("no more than 128 characters")
    if is_common_password(password):
        violations.append("a password that is not common or easily guessed")
    return tuple(violations)


def validate_government_admin_password(password: str) -> str:
    violations = admin_password_violations(password)
    if violations:
        requirements = "; ".join(violations)
        raise ValueError(f"Password must meet these requirements: {requirements}.")
    return password


def hash_password(password: str) -> str:
    return password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return password_hasher.verify(password, password_hash)


def verify_unknown_user_password(password: str) -> None:
    password_hasher.verify(password, _DUMMY_PASSWORD_HASH)


def token_digest(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_access_token(subject: UUID, session_id: UUID, settings: Settings) -> tuple[str, int]:
    expires_in = settings.access_token_minutes * 60
    now = datetime.now(UTC)
    token = jwt.encode(
        {
            "sub": str(subject),
            "sid": str(session_id),
            "typ": "access",
            "iat": now,
            "exp": now + timedelta(seconds=expires_in),
            "iss": settings.jwt_issuer,
            "aud": settings.jwt_audience,
        },
        settings.jwt_secret_key.get_secret_value(),
        algorithm="HS256",
    )
    return token, expires_in


def create_refresh_token(
    subject: UUID,
    session_id: UUID,
    expires_at: datetime,
    settings: Settings,
    remember_me: bool = False,
) -> tuple[str, str]:
    token = jwt.encode(
        {
            "sub": str(subject),
            "sid": str(session_id),
            "jti": secrets.token_urlsafe(24),
            "typ": "refresh",
            "remember_me": remember_me,
            "iat": datetime.now(UTC),
            "exp": expires_at,
            "iss": settings.jwt_issuer,
            "aud": f"{settings.jwt_audience}-refresh",
        },
        settings.jwt_secret_key.get_secret_value(),
        algorithm="HS256",
    )
    return token, token_digest(token)
