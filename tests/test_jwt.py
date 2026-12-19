from datetime import UTC, datetime, timedelta

import jwt
import pytest

from app.core.config import settings
from app.core.security import (
    ALGORITHM,
    create_access_token,
    decode_access_token,
)


def test_create_access_token():

    token = create_access_token({"sub": "1"})

    assert isinstance(token, str)
    assert len(token) > 0


def test_access_token_contains_user_id():

    token = create_access_token({"sub": "123"})

    decoded = jwt.decode(
        token,
        settings.secret_key.get_secret_value(),
        algorithms=[ALGORITHM],
    )

    assert decoded["sub"] == "123"


def test_access_token_contains_expiration():

    token = create_access_token({"sub": "123"})

    decoded = jwt.decode(
        token,
        settings.secret_key.get_secret_value(),
        algorithms=[ALGORITHM],
    )

    assert "exp" in decoded


def test_custom_token_expiration():

    token = create_access_token(
        {"sub": "123"},
        expires_delta=timedelta(minutes=5),
    )

    decoded = jwt.decode(
        token,
        settings.secret_key.get_secret_value(),
        algorithms=[ALGORITHM],
    )

    assert decoded["sub"] == "123"


def test_decode_valid_access_token():

    token = create_access_token({"sub": "123"})

    payload = decode_access_token(token)

    assert payload["sub"] == "123"


def test_decode_token_with_invalid_secret():

    token = jwt.encode(
        {"sub": "123"},
        "incorrect-secret-key-for-testing-32-bytes",
        algorithm="HS256",
    )

    with pytest.raises(jwt.InvalidTokenError):
        decode_access_token(token)


def test_decode_expired_token():

    from datetime import timedelta

    token = jwt.encode(
        {
            "sub": "123",
            "iat": datetime.now(UTC) - timedelta(minutes=2),
            "exp": datetime.now(UTC) - timedelta(minutes=1),
        },
        settings.secret_key.get_secret_value(),
        algorithm=ALGORITHM,
    )

    with pytest.raises(jwt.ExpiredSignatureError):
        decode_access_token(token)


def test_decode_token_without_subject():

    token = jwt.encode(
        {"exp": 9999999999},
        settings.secret_key.get_secret_value(),
        algorithm=ALGORITHM,
    )

    with pytest.raises(jwt.MissingRequiredClaimError):
        decode_access_token(token)
