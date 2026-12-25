from uuid import uuid4

import jwt
from pydantic import SecretStr

from app.config import Settings
from app.security import create_access_token, hash_password, verify_password


def test_password_hash_verifies_only_original_password() -> None:
    hashed = hash_password("Correct-horse-battery-41")

    assert hashed != "Correct-horse-battery-41"
    assert verify_password("Correct-horse-battery-41", hashed)
    assert not verify_password("incorrect-password", hashed)


def test_access_token_has_expiring_admin_identity_claims() -> None:
    settings = Settings(
        _env_file=None,
        database_url="postgresql+psycopg://user:pass@localhost:3030/hubiye_test",
        jwt_secret_key=SecretStr("test-only-secret-key-with-at-least-32-chars"),
        app_environment="test",
    )
    user_id = uuid4()
    session_id = uuid4()

    token, expires_in = create_access_token(user_id, session_id, settings)
    claims = jwt.decode(
        token,
        settings.jwt_secret_key.get_secret_value(),
        algorithms=["HS256"],
        issuer=settings.jwt_issuer,
        audience=settings.jwt_audience,
    )

    assert claims["sub"] == str(user_id)
    assert claims["sid"] == str(session_id)
    assert expires_in == settings.access_token_minutes * 60
