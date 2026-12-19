from functools import lru_cache

import redis

from app.core.config import settings


@lru_cache(maxsize=1)
def get_redis_client() -> redis.Redis | None:
    """
    Return one reusable Redis client for the application.
    """

    if not settings.redis_enabled:
        return None

    return redis.Redis.from_url(
        settings.redis_url,
        decode_responses=True,
        socket_connect_timeout=2,
        socket_timeout=2,
    )


def close_redis_client() -> None:
    """
    Close the shared Redis connection pool.
    """

    if get_redis_client.cache_info().currsize:
        client = get_redis_client()

        if client is not None:
            client.close()

        get_redis_client.cache_clear()
