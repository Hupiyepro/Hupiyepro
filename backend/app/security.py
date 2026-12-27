import hashlib
import re
import secrets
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
