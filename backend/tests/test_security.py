from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.core.config import Settings
from app.core.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_password_hash_round_trip() -> None:
    encoded = hash_password("correct-horse-battery-staple")
    assert encoded != "correct-horse-battery-staple"
    assert verify_password("correct-horse-battery-staple", encoded)
    assert not verify_password("wrong-password", encoded)


def test_access_token_round_trip() -> None:
    settings = Settings(secret_key="test-secret-key-with-at-least-24-characters")
    user_id = uuid4()
    session_id = uuid4()
    token = create_access_token(user_id, session_id, settings)
    assert decode_access_token(token, settings) == (user_id, session_id)


def test_production_rejects_insecure_defaults() -> None:
    with pytest.raises(ValidationError, match="生产环境安全配置不完整"):
        Settings(environment="production")
    secure = Settings(
        environment="production",
        secret_key="production-secret-key-with-at-least-32-characters",
        data_encryption_key="independent-production-data-encryption-key",
        frontend_url="https://invest.example.com",
        secure_cookies=True,
        expose_verification_token=False,
    )
    assert secure.is_production
