import math
from collections.abc import Awaitable
from typing import cast

from redis.asyncio import Redis

from app.integrations.redis_rate_limiter import (
    FIXED_WINDOW_SCRIPT,
    RateLimitDecision,
)


class AsyncRedisFixedWindowRateLimiter:
    def __init__(
        self,
        redis_client: Redis,
        max_requests: int = 5,
        window_seconds: float = 60,
        key_prefix: str = "flowpilot:inbound_rate_limit",
    ):

        if max_requests < 1:
            raise ValueError("max_requests must be at least 1")

        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")

        if not key_prefix:
            raise ValueError("key_prefix cannot be empty")

        self.redis_client = redis_client
        self.max_requests = max_requests
        self.window_ms = int(window_seconds * 1000)
        self.key_prefix = key_prefix

        if self.window_ms < 1:
            raise ValueError("window_seconds must be at least 0.001")

    async def acquire(
        self,
        identifier: str = "global",
    ) -> RateLimitDecision:

        if not identifier:
            raise ValueError("identifier cannot be empty")

        key = f"{self.key_prefix}:{identifier}"

        result = cast(
            Awaitable[list[int]],
            self.redis_client.eval(
                FIXED_WINDOW_SCRIPT,
                1,
                key,
                str(self.max_requests),
                str(self.window_ms),
            ),
        )

        allowed, remaining, ttl_ms = await result

        retry_after = math.ceil(ttl_ms / 1000) if not allowed and ttl_ms > 0 else 0.0

        return RateLimitDecision(
            allowed=bool(allowed),
            remaining=int(remaining),
            retry_after=retry_after,
        )
