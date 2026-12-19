from redis.exceptions import RedisError
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Receive, Scope, Send

from app.core.config import settings
from app.integrations.async_redis_rate_limiter import (
    AsyncRedisFixedWindowRateLimiter,
)


class RateLimitMiddleware:
    def __init__(
        self,
        app: ASGIApp,
        limiter: AsyncRedisFixedWindowRateLimiter | None = None,
        exempt_paths: set[str] | None = None,
    ):
        self.app = app
        self.limiter = limiter

        self.exempt_paths = exempt_paths or {
            "/",
            "/health",
            "/ready",
        }

    async def __call__(
        self,
        scope: Scope,
        receive: Receive,
        send: Send,
    ) -> None:

        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        if not settings.rate_limit_enabled:
            await self.app(scope, receive, send)
            return

        app = scope.get("app")

        if app is not None and getattr(app.state, "testing", False):
            await self.app(scope, receive, send)
            return

        path = scope["path"]

        if path in self.exempt_paths:
            await self.app(scope, receive, send)
            return

        client = scope.get("client")
        client_ip = client[0] if client else "unknown"

        limiter: AsyncRedisFixedWindowRateLimiter | None = self.limiter

        if limiter is None and app is not None:
            limiter = getattr(app.state, "rate_limiter", None)

        if limiter is None:
            await self.app(scope, receive, send)
            return

        try:
            decision = await limiter.acquire(identifier=client_ip)

        except RedisError:
            response = JSONResponse(
                status_code=503,
                content={"detail": "Rate limiting service unavailable"},
            )
            await response(scope, receive, send)
            return

        if not decision.allowed:
            response = JSONResponse(
                status_code=429,
                content={"detail": "Too many requests"},
                headers={
                    "Retry-After": str(int(decision.retry_after)),
                    "X-RateLimit-Limit": str(limiter.max_requests),
                    "X-RateLimit-Remaining": "0",
                },
            )
            await response(scope, receive, send)
            return

        async def send_with_rate_limit_headers(message):

            if message["type"] == "http.response.start":
                headers = list(message.get("headers", []))

                headers.extend(
                    [
                        (
                            b"x-ratelimit-limit",
                            str(limiter.max_requests).encode(),
                        ),
                        (
                            b"x-ratelimit-remaining",
                            str(decision.remaining).encode(),
                        ),
                    ]
                )

                message = {
                    **message,
                    "headers": headers,
                }

            await send(message)

        await self.app(
            scope,
            receive,
            send_with_rate_limit_headers,
        )
