from unittest.mock import AsyncMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError as RedisConnectionError

from app.integrations.async_redis_rate_limiter import (
    AsyncRedisFixedWindowRateLimiter,
)
from app.integrations.redis_rate_limiter import RateLimitDecision
from app.middleware.rate_limit import RateLimitMiddleware


class FakeRateLimiter:
    def __init__(
        self,
        max_requests=5,
        allowed=True,
    ):
        self.max_requests = max_requests
        self.allowed = allowed
        self.calls = 0

    async def acquire(self, identifier="global"):
        self.calls += 1

        if self.calls > self.max_requests:
            return RateLimitDecision(
                allowed=False,
                remaining=0,
                retry_after=30,
            )

        return RateLimitDecision(
            allowed=self.allowed,
            remaining=self.max_requests - self.calls,
            retry_after=0,
        )


@pytest.fixture
def middleware_app():

    app = FastAPI()

    app.state.testing = False

    limiter = FakeRateLimiter()

    app.state.rate_limiter = limiter

    app.add_middleware(RateLimitMiddleware)

    @app.get("/test")
    async def test_endpoint():
        return {"message": "success"}

    return app, limiter


def test_middleware_allows_requests(middleware_app):

    app, limiter = middleware_app

    with TestClient(app) as client:
        response = client.get("/test")

        assert response.status_code == 200

        assert response.headers["X-RateLimit-Limit"] == "5"
        assert response.headers["X-RateLimit-Remaining"] == "4"

        assert limiter.calls == 1


def test_middleware_blocks_excess_requests(middleware_app):

    app, _limiter = middleware_app

    with TestClient(app) as client:
        for _ in range(5):
            response = client.get("/test")
            assert response.status_code == 200

        response = client.get("/test")

        assert response.status_code == 429

        assert response.json() == {"detail": "Too many requests"}

        assert response.headers["Retry-After"] == "30"

        assert response.headers["X-RateLimit-Limit"] == "5"

        assert response.headers["X-RateLimit-Remaining"] == "0"


def test_middleware_exempts_health_endpoint(middleware_app):

    app, limiter = middleware_app

    with TestClient(app) as client:
        response = client.get("/health")

        assert response.status_code == 404

        assert limiter.calls == 0


def test_middleware_bypasses_test_mode(middleware_app):

    app, limiter = middleware_app

    app.state.testing = True

    with TestClient(app) as client:
        response = client.get("/test")

        assert response.status_code == 200

        assert limiter.calls == 0


def test_middleware_returns_503_when_redis_fails():

    app = FastAPI()

    app.state.testing = False

    limiter = AsyncMock(spec=AsyncRedisFixedWindowRateLimiter)

    limiter.max_requests = 5

    limiter.acquire.side_effect = RedisConnectionError("Redis unavailable")

    app.state.rate_limiter = limiter

    app.add_middleware(RateLimitMiddleware)

    @app.get("/test")
    async def test_endpoint():
        return {"message": "success"}

    with TestClient(app) as client:
        response = client.get("/test")

        assert response.status_code == 503

        assert response.json() == {"detail": "Rate limiting service unavailable"}


def test_middleware_bypasses_when_rate_limiting_disabled(
    middleware_app,
    monkeypatch,
):
    app, limiter = middleware_app

    monkeypatch.setattr(
        "app.middleware.rate_limit.settings.rate_limit_enabled",
        False,
    )

    with TestClient(app) as client:
        response = client.get("/test")

    assert response.status_code == 200
    assert limiter.calls == 0
