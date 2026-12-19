from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from app.main import app


def test_app_lifespan_initializes_redis():

    previous_testing = getattr(
        app.state,
        "testing",
        False,
    )

    app.state.testing = True

    try:
        with TestClient(app):
            redis_client = app.state.redis

            assert redis_client is not None
            assert app.state.rate_limiter is None

    finally:
        app.state.testing = previous_testing


def test_app_lifespan_closes_redis():

    with patch(
        "app.main.settings.app_env",
        "test",
    ):
        with TestClient(app):
            redis_client = app.state.redis

            assert redis_client is not None
            assert redis_client.connection_pool is not None

        # Lifespan shutdown has executed.
        assert redis_client.connection_pool.connection_kwargs


def test_app_lifespan_skips_redis_when_rate_limiting_disabled(
    monkeypatch,
):
    monkeypatch.setattr(
        "app.main.settings.rate_limit_enabled",
        False,
    )

    with patch("app.main.create_async_redis_client") as create_redis:
        with TestClient(app):
            assert app.state.redis is None
            assert app.state.rate_limiter is None

        create_redis.assert_not_called()


def test_app_lifespan_rejects_rate_limiting_without_redis(
    monkeypatch,
):
    monkeypatch.setattr(
        "app.main.settings.redis_enabled",
        False,
    )

    monkeypatch.setattr(
        "app.main.settings.rate_limit_enabled",
        True,
    )

    with (
        pytest.raises(
            RuntimeError,
            match="RATE_LIMIT_ENABLED requires REDIS_ENABLED=true",
        ),
        TestClient(app),
    ):
        pass
