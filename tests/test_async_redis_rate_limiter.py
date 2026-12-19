import pytest
import redis.asyncio as redis

from app.integrations.async_redis_rate_limiter import (
    AsyncRedisFixedWindowRateLimiter,
)


@pytest.mark.asyncio
async def test_async_rate_limiter_allows_requests():

    client = redis.Redis.from_url(
        "redis://127.0.0.1:6379/0",
        decode_responses=True,
    )

    limiter = AsyncRedisFixedWindowRateLimiter(
        redis_client=client,
        max_requests=3,
        window_seconds=60,
    )

    identifier = "test-async-allow"

    try:
        await client.delete(f"flowpilot:inbound_rate_limit:{identifier}")

        first = await limiter.acquire(identifier)
        second = await limiter.acquire(identifier)
        third = await limiter.acquire(identifier)

        assert first.allowed is True
        assert first.remaining == 2

        assert second.allowed is True
        assert second.remaining == 1

        assert third.allowed is True
        assert third.remaining == 0

    finally:
        await client.delete(f"flowpilot:inbound_rate_limit:{identifier}")
        await client.aclose()


@pytest.mark.asyncio
async def test_async_rate_limiter_rejects_excess_requests():

    client = redis.Redis.from_url(
        "redis://127.0.0.1:6379/0",
        decode_responses=True,
    )

    limiter = AsyncRedisFixedWindowRateLimiter(
        redis_client=client,
        max_requests=2,
        window_seconds=60,
    )

    identifier = "test-async-reject"

    try:
        await client.delete(f"flowpilot:inbound_rate_limit:{identifier}")

        await limiter.acquire(identifier)
        await limiter.acquire(identifier)

        decision = await limiter.acquire(identifier)

        assert decision.allowed is False
        assert decision.remaining == 0
        assert decision.retry_after > 0

    finally:
        await client.delete(f"flowpilot:inbound_rate_limit:{identifier}")
        await client.aclose()
