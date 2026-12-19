import uuid

import redis

from app.integrations.redis_rate_limiter import (
    RedisFixedWindowRateLimiter,
)


def test_redis_rate_limiter_allows_requests():

    client = redis.Redis(
        host="localhost",
        port=6379,
        decode_responses=True,
    )

    prefix = f"test:rate_limit:{uuid.uuid4()}"

    limiter = RedisFixedWindowRateLimiter(
        redis_client=client,
        max_requests=3,
        window_seconds=60,
        key_prefix=prefix,
    )

    try:
        first = limiter.acquire()
        second = limiter.acquire()
        third = limiter.acquire()

        assert first.allowed is True
        assert second.allowed is True
        assert third.allowed is True

        assert first.remaining == 2
        assert second.remaining == 1
        assert third.remaining == 0

    finally:
        client.delete(f"{prefix}:global")
        client.close()


def test_redis_rate_limiter_rejects_excess_requests():

    client = redis.Redis(
        host="localhost",
        port=6379,
        decode_responses=True,
    )

    prefix = f"test:rate_limit:{uuid.uuid4()}"

    limiter = RedisFixedWindowRateLimiter(
        redis_client=client,
        max_requests=2,
        window_seconds=60,
        key_prefix=prefix,
    )

    try:
        limiter.acquire()
        limiter.acquire()

        third = limiter.acquire()

        assert third.allowed is False
        assert third.remaining == 0
        assert third.retry_after > 0

    finally:
        client.delete(f"{prefix}:global")
        client.close()


def test_redis_rate_limiter_uses_separate_identifiers():

    client = redis.Redis(
        host="localhost",
        port=6379,
        decode_responses=True,
    )

    prefix = f"test:rate_limit:{uuid.uuid4()}"

    limiter = RedisFixedWindowRateLimiter(
        redis_client=client,
        max_requests=1,
        window_seconds=60,
        key_prefix=prefix,
    )

    try:
        company_one = limiter.acquire("company:1")
        company_two = limiter.acquire("company:2")

        assert company_one.allowed is True
        assert company_two.allowed is True

        # Company 1 has already used its allowance.
        company_one_again = limiter.acquire("company:1")

        assert company_one_again.allowed is False

    finally:
        client.delete(
            f"{prefix}:company:1",
            f"{prefix}:company:2",
        )
        client.close()
