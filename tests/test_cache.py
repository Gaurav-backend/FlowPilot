import logging

import fakeredis
import pytest
import redis
from redis.exceptions import RedisError

from app.integrations import cache


def test_delete_cache_pattern_handles_redis_failure(monkeypatch):

    class BrokenRedisClient:
        def scan_iter(self, match, count):
            raise redis.RedisError("Redis connection failed")

    def fake_get_redis_client():
        return BrokenRedisClient()

    monkeypatch.setattr(
        cache,
        "get_redis_client",
        fake_get_redis_client,
    )

    result = cache.delete_cache_pattern("flowpilot:shipments:1:*")

    assert result == 0


@pytest.fixture
def fake_redis(monkeypatch):
    """Provide an isolated in-memory Redis client."""

    redis_client = fakeredis.FakeRedis(
        decode_responses=True,
    )

    monkeypatch.setattr(
        cache,
        "get_redis_client",
        lambda: redis_client,
    )

    return redis_client


def test_cache_miss(fake_redis):
    """A missing key should return None."""

    result = cache.get_cache("test:missing")

    assert result is None


def test_cache_hit(fake_redis):
    """An existing key should return the stored JSON data."""

    expected_data = {
        "tracking_number": "FLOW1001",
        "status": "in_transit",
    }

    cache.set_cache(
        "test:shipment:1",
        expected_data,
    )

    result = cache.get_cache("test:shipment:1")

    assert result == expected_data


def test_cache_set_uses_requested_ttl(fake_redis):
    """Redis should receive and apply the requested TTL."""

    result = cache.set_cache(
        key="test:ttl",
        value={"status": "pending"},
        ttl=60,
    )

    assert result is True

    remaining_ttl = fake_redis.ttl("test:ttl")

    assert 0 < remaining_ttl <= 60


def test_cache_rejects_invalid_ttl(fake_redis):
    """A zero or negative TTL should raise ValueError."""

    with pytest.raises(ValueError):
        cache.set_cache(
            key="test:invalid-ttl",
            value={"status": "pending"},
            ttl=0,
        )


def test_cache_functions_handle_redis_unavailable(
    monkeypatch,
):
    """Cache operations should fail gracefully without Redis."""

    monkeypatch.setattr(
        cache,
        "get_redis_client",
        lambda: None,
    )

    assert cache.get_cache("test:key") is None

    assert (
        cache.set_cache(
            "test:key",
            {"status": "pending"},
        )
        is False
    )

    assert cache.delete_cache("test:key") is False

    assert cache.delete_cache_pattern("test:*") == 0


def test_cache_handles_redis_connection_errors(
    monkeypatch,
    caplog,
):
    """Redis errors should not crash cache operations or go unlogged."""

    class BrokenRedis:
        def get(self, key):
            raise RedisError("Redis connection failed")

        def set(self, key, value, ex=None):
            raise RedisError("Redis connection failed")

        def delete(self, *keys):
            raise RedisError("Redis connection failed")

        def scan_iter(self, match=None, count=None):
            raise RedisError("Redis connection failed")

    monkeypatch.setattr(
        cache,
        "get_redis_client",
        lambda: BrokenRedis(),
    )

    caplog.set_level(
        logging.WARNING,
        logger="app.integrations.cache",
    )

    # Cache operations should fail gracefully.
    assert cache.get_cache("test:key") is None

    assert (
        cache.set_cache(
            "test:key",
            {"status": "pending"},
        )
        is False
    )

    assert cache.delete_cache("test:key") is False

    assert cache.delete_cache_pattern("test:*") == 0

    # Verify that all four failures were logged.
    assert "Redis cache read failed" in caplog.text
    assert "Redis cache write failed" in caplog.text
    assert "Redis cache deletion failed" in caplog.text
    assert "Redis cache pattern deletion failed" in caplog.text


def test_get_cache_handles_redis_client_initialization_failure(
    monkeypatch,
    caplog,
):

    def broken_client():
        raise RedisError("Redis initialization failed")

    monkeypatch.setattr(
        cache,
        "get_redis_client",
        broken_client,
    )

    caplog.set_level(logging.WARNING)

    assert cache.get_cache("test:key") is None

    assert "Redis cache read failed" in caplog.text


def test_set_cache_handles_redis_client_initialization_failure(
    monkeypatch,
    caplog,
):

    def broken_client():
        raise RedisError("Redis initialization failed")

    monkeypatch.setattr(
        cache,
        "get_redis_client",
        broken_client,
    )

    caplog.set_level(logging.WARNING)

    assert (
        cache.set_cache(
            "test:key",
            {"status": "pending"},
        )
        is False
    )

    assert "Redis cache write failed" in caplog.text
