import time
from collections.abc import Callable
from typing import ClassVar

import httpx
import redis

from app.core.config import settings
from app.integrations.rate_limiter import FixedWindowRateLimiter
from app.integrations.redis_client import get_redis_client
from app.integrations.redis_rate_limiter import (
    RedisFixedWindowRateLimiter,
)


class TrackingAPIError(Exception):
    """Raised when the external tracking API fails."""


class TrackingRateLimitError(TrackingAPIError):
    """Raised when the outbound tracking request limit is reached."""


class TrackingRateLimiterUnavailableError(TrackingAPIError):
    """Raised when Redis cannot enforce the tracking request limit."""


class TrackingAPIClient:
    RETRYABLE_STATUS_CODES: ClassVar[frozenset[int]] = frozenset({429, 502, 503, 504})

    def __init__(
        self,
        base_url: str | None = None,
        api_key: str | None = None,
        timeout: float = 10.0,
        transport: httpx.BaseTransport | None = None,
        max_retries: int = 2,
        initial_retry_delay: float = 1.0,
        max_retry_delay: float = 30.0,
        sleep_func: Callable[[float], None] = time.sleep,
        rate_limiter: FixedWindowRateLimiter | None = None,
        redis_rate_limiter: RedisFixedWindowRateLimiter | None = None,
    ):
        self.api_key = api_key
        self.max_retries = max_retries
        self.initial_retry_delay = initial_retry_delay
        self.max_retry_delay = max_retry_delay
        self.sleep_func = sleep_func
        self.rate_limiter = rate_limiter
        self.redis_rate_limiter = redis_rate_limiter

        headers = {
            "Accept": "application/json",
            "Content-Type": "application/json",
        }

        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"

        self.client = httpx.Client(
            base_url=base_url or settings.tracking_api_base_url,
            headers=headers,
            auth=(api_key, "") if api_key else None,
            timeout=timeout,
            transport=transport,
        )

    def _get_retry_delay(
        self,
        response: httpx.Response,
        retry_number: int,
    ) -> float | None:

        retry_after = response.headers.get("Retry-After")

        if retry_after is not None:
            try:
                delay = float(retry_after)

                if delay < 0:
                    raise ValueError

                # Never retry earlier than the provider requests.
                # If the requested wait is too long, stop retrying.
                if delay > self.max_retry_delay:
                    return None

                return delay

            except ValueError:
                # Invalid Retry-After: use exponential backoff.
                pass

        delay = self.initial_retry_delay * (2 ** (retry_number - 1))

        return min(delay, self.max_retry_delay)

    def _check_rate_limit(self) -> None:

        if self.rate_limiter is not None and not self.rate_limiter.acquire():
            raise TrackingRateLimitError(
                "Outbound tracking API rate limit exceeded. "
                f"Try again in {self.rate_limiter.retry_after:.2f} seconds."
            )

        if self.redis_rate_limiter is not None:
            try:
                decision = self.redis_rate_limiter.acquire(
                    identifier="tracking_provider"
                )

            except redis.RedisError as exc:
                raise TrackingRateLimiterUnavailableError(
                    "Tracking rate limiter is unavailable."
                ) from exc

            if not decision.allowed:
                raise TrackingRateLimitError(
                    "Outbound tracking API rate limit exceeded. "
                    f"Try again in {decision.retry_after} seconds."
                )

    def create_tracker(
        self,
        tracking_number: str,
        carrier: str | None = None,
    ) -> dict:

        payload = {
            "tracker": {
                "tracking_code": tracking_number,
            }
        }

        if carrier:
            payload["tracker"]["carrier"] = carrier

        try:
            response = self.client.post(
                "/trackers",
                json=payload,
            )

            response.raise_for_status()

            return response.json()

        except httpx.HTTPStatusError as exc:
            try:
                error_details = exc.response.json()

            except ValueError:
                error_details = exc.response.text

            raise TrackingAPIError(
                f"EasyPost returned HTTP {exc.response.status_code}: {error_details}"
            ) from exc

        except httpx.TimeoutException as exc:
            raise TrackingAPIError("EasyPost tracking request timed out") from exc

        except httpx.RequestError as exc:
            raise TrackingAPIError("Could not communicate with EasyPost") from exc

        except ValueError as exc:
            raise TrackingAPIError("EasyPost returned invalid JSON") from exc

    def get_tracking_info(
        self,
        tracking_number: str,
    ) -> dict:

        for attempt in range(self.max_retries + 1):
            self._check_rate_limit()

            try:
                response = self.client.get(
                    "/trackers",
                    params={
                        "tracking_codes[]": tracking_number,
                    },
                )

            except (
                httpx.TimeoutException,
                httpx.ConnectError,
            ) as exc:
                if attempt >= self.max_retries:
                    if isinstance(exc, httpx.TimeoutException):
                        message = "Tracking provider request timed out after retries"
                    else:
                        message = "Could not connect to tracking provider after retries"

                    raise TrackingAPIError(message) from exc

                delay = min(
                    self.initial_retry_delay * (2**attempt),
                    self.max_retry_delay,
                )

                self.sleep_func(delay)
                continue

            except httpx.RequestError as exc:
                raise TrackingAPIError(
                    "Could not communicate with tracking provider"
                ) from exc

            if (
                response.status_code in self.RETRYABLE_STATUS_CODES
                and attempt < self.max_retries
            ):
                delay = self._get_retry_delay(
                    response,
                    retry_number=attempt + 1,
                )

                if delay is not None:
                    self.sleep_func(delay)
                    continue

            try:
                response.raise_for_status()

            except httpx.HTTPStatusError as exc:
                raise TrackingAPIError(
                    f"Tracking provider returned HTTP {exc.response.status_code}"
                ) from exc

            try:
                data = response.json()

            except ValueError as exc:
                raise TrackingAPIError(
                    "Tracking provider returned invalid JSON"
                ) from exc

            if not isinstance(data, dict):
                raise TrackingAPIError(
                    "Tracking provider returned an unexpected response"
                )

            trackers = data.get("trackers")

            if not isinstance(trackers, list):
                raise TrackingAPIError(
                    "Tracking provider returned an invalid trackers list"
                )

            if not trackers:
                raise TrackingAPIError(
                    f"No tracker found for tracking number: {tracking_number}"
                )

            matching_trackers = [
                tracker
                for tracker in trackers
                if isinstance(tracker, dict)
                and tracker.get("tracking_code") == tracking_number
            ]

            if not matching_trackers:
                raise TrackingAPIError(
                    f"No tracker found for tracking number: {tracking_number}"
                )
            return matching_trackers[0]

        raise TrackingAPIError("Tracking provider request failed")

    def close(self):
        self.client.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()


def get_tracking_client() -> TrackingAPIClient:

    api_key = (
        settings.tracking_api_key.get_secret_value()
        if settings.tracking_api_key
        else None
    )

    redis_rate_limiter = None

    if settings.redis_enabled:
        redis_client = get_redis_client()

        if redis_client is None:
            raise TrackingRateLimiterUnavailableError(
                "Redis is enabled but no Redis client is available."
            )

        redis_rate_limiter = RedisFixedWindowRateLimiter(
            redis_client=redis_client,
            max_requests=settings.tracking_rate_limit_max_requests,
            window_seconds=settings.tracking_rate_limit_window_seconds,
        )

    return TrackingAPIClient(
        base_url=settings.tracking_api_base_url,
        api_key=api_key,
        redis_rate_limiter=redis_rate_limiter,
    )
