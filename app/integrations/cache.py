import json
import logging
from typing import Any, cast

from redis import Redis as SyncRedis
from redis.exceptions import RedisError

from app.integrations.redis_client import get_redis_client

logger = logging.getLogger(__name__)


DEFAULT_CACHE_TTL = 300


def get_cache(key: str) -> Any | None:
    """
    Retrieve JSON data from Redis.

    Returns None when the key does not exist
    or Redis is unavailable.
    """
    try:
        redis_client = get_redis_client()

        if redis_client is None:
            return None

        sync_redis_client = cast(SyncRedis, redis_client)

        cached_value = cast(
            str | bytes | bytearray | None,
            sync_redis_client.get(key),
        )

        if cached_value is None:
            return None

        return json.loads(cached_value)

    except json.JSONDecodeError:
        logger.warning("Invalid JSON found in cache for key: %s", key)
        return None

    except RedisError:
        logger.warning(
            "Redis cache read failed for key: %s",
            key,
            exc_info=True,
        )
        return None


def set_cache(
    key: str,
    value: Any,
    ttl: int = DEFAULT_CACHE_TTL,
) -> bool:
    """
    Store JSON data in Redis with an expiration time.
    """
    if ttl <= 0:
        raise ValueError("Cache TTL must be greater than zero")

    try:
        redis_client = get_redis_client()

        if redis_client is None:
            return False

        sync_redis_client = cast(SyncRedis, redis_client)

        serialized_value = json.dumps(value)

        return bool(
            sync_redis_client.set(
                key,
                serialized_value,
                ex=ttl,
            )
        )

    except RedisError:
        logger.warning(
            "Redis cache write failed for key: %s",
            key,
            exc_info=True,
        )
        return False


def delete_cache(key: str) -> bool:
    """Delete a cached value from Redis."""

    try:
        redis_client = get_redis_client()

        if redis_client is None:
            return False

        sync_redis_client = cast(SyncRedis, redis_client)

        return bool(sync_redis_client.delete(key))

    except RedisError:
        logger.warning(
            "Redis cache deletion failed for key: %s",
            key,
            exc_info=True,
        )
        return False


def delete_cache_pattern(pattern: str) -> int:
    """
    Delete all Redis cache keys matching a pattern.

    Uses SCAN rather than KEYS to avoid blocking Redis.
    Returns the number of deleted keys.
    """

    deleted_count = 0

    try:
        redis_client = get_redis_client()

        if redis_client is None:
            return 0

        sync_redis_client = cast(SyncRedis, redis_client)

        batch = []

        for key in sync_redis_client.scan_iter(
            match=pattern,
            count=100,
        ):
            batch.append(key)

            if len(batch) >= 100:
                deleted_count += cast(
                    int,
                    sync_redis_client.delete(*batch),
                )
                batch.clear()

        if batch:
            deleted_count += cast(
                int,
                sync_redis_client.delete(*batch),
            )

        return deleted_count

    except RedisError:
        logger.warning(
            "Redis cache pattern deletion failed: %s",
            pattern,
            exc_info=True,
        )
        return 0
