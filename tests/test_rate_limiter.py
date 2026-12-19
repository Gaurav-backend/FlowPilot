import pytest

from app.integrations.rate_limiter import FixedWindowRateLimiter


def test_rate_limiter_allows_requests_within_limit():

    limiter = FixedWindowRateLimiter(
        max_requests=3,
        window_seconds=60,
    )

    assert limiter.acquire() is True
    assert limiter.acquire() is True
    assert limiter.acquire() is True


def test_rate_limiter_rejects_requests_after_limit():

    limiter = FixedWindowRateLimiter(
        max_requests=2,
        window_seconds=60,
    )

    assert limiter.acquire() is True
    assert limiter.acquire() is True

    assert limiter.acquire() is False


def test_rate_limiter_resets_after_window():

    current_time = [100.0]

    limiter = FixedWindowRateLimiter(
        max_requests=2,
        window_seconds=60,
        clock=lambda: current_time[0],
    )

    assert limiter.acquire() is True
    assert limiter.acquire() is True
    assert limiter.acquire() is False

    # Advance simulated time by 60 seconds.
    current_time[0] += 60

    assert limiter.acquire() is True


def test_rate_limiter_returns_retry_after():

    current_time = [100.0]

    limiter = FixedWindowRateLimiter(
        max_requests=1,
        window_seconds=60,
        clock=lambda: current_time[0],
    )

    assert limiter.acquire() is True
    assert limiter.acquire() is False

    assert limiter.retry_after == 60.0

    current_time[0] += 20

    assert limiter.retry_after == 40.0


def test_rate_limiter_rejects_invalid_configuration():

    with pytest.raises(ValueError):
        FixedWindowRateLimiter(max_requests=0)

    with pytest.raises(ValueError):
        FixedWindowRateLimiter(window_seconds=0)
