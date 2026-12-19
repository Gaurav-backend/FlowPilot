import math
from dataclasses import dataclass

import redis

FIXED_WINDOW_SCRIPT = """
local key = KEYS[1]
local max_requests = tonumber(ARGV[1])
local window_ms = tonumber(ARGV[2])

local count = redis.call("INCR", key)

if count == 1 then
    redis.call("PEXPIRE", key, window_ms)
end

local ttl = redis.call("PTTL", key)

if count > max_requests then
    return {0, 0, ttl}
end

return {1, max_requests - count, ttl}
"""


@dataclass(frozen=True)
class RateLimitDecision:
    allowed: bool
    remaining: int
    retry_after: float


class RedisFixedWindowRateLimiter:
    def __init__(
        self,
        redis_client: redis.Redis,
        max_requests: int = 5,
        window_seconds: float = 60,
        key_prefix: str = "flowpilot:rate_limit",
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

        self.script = self.redis_client.register_script(FIXED_WINDOW_SCRIPT)

    def acquire(
        self,
        identifier: str = "global",
    ) -> RateLimitDecision:

        if not identifier:
            raise ValueError("identifier cannot be empty")

        key = f"{self.key_prefix}:{identifier}"

        allowed, remaining, ttl_ms = self.script(
            keys=[key],
            args=[
                self.max_requests,
                self.window_ms,
            ],
        )

        retry_after = math.ceil(ttl_ms / 1000) if not allowed and ttl_ms > 0 else 0.0

        return RateLimitDecision(
            allowed=bool(allowed),
            remaining=int(remaining),
            retry_after=retry_after,
        )
