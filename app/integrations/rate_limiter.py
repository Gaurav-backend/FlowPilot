import time
from collections.abc import Callable
from threading import Lock


class FixedWindowRateLimiter:
    """
    Allows a fixed number of requests within a time window.
    """

    def __init__(
        self,
        max_requests: int = 5,
        window_seconds: float = 60.0,
        clock: Callable[[], float] = time.monotonic,
    ):
        if max_requests < 1:
            raise ValueError("max_requests must be at least 1")

        if window_seconds <= 0:
            raise ValueError("window_seconds must be positive")

        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self.clock = clock

        self._window_started: float | None = None
        self._request_count = 0
        self._lock = Lock()

    def acquire(self) -> bool:
        """
        Returns True if a request is allowed.
        Returns False if the rate limit has been reached.
        """

        with self._lock:
            now = self.clock()

            # Start the window when the first request arrives.
            if self._window_started is None:
                self._window_started = now

            elapsed = now - self._window_started

            # Reset the counter when the window expires.
            if elapsed >= self.window_seconds:
                self._window_started = now
                self._request_count = 0

            # Reject requests after reaching the limit.
            if self._request_count >= self.max_requests:
                return False

            self._request_count += 1
            return True

    @property
    def retry_after(self) -> float:
        """Returns seconds remaining until the window resets."""

        with self._lock:
            if self._window_started is None:
                return 0.0

            elapsed = self.clock() - self._window_started

            return max(
                0.0,
                self.window_seconds - elapsed,
            )
