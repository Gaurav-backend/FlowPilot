from redis.asyncio import Redis

from app.core.config import settings


def create_async_redis_client() -> Redis | None:
    """
    Create an asynchronous Redis client for FastAPI.
    """

    if not settings.redis_enabled:
        return None

    return Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2,
    )
