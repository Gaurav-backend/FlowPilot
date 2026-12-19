import base64

import httpx
import pytest
import redis

from app.integrations.tracking_client import (
    TrackingAPIClient,
    TrackingAPIError,
    TrackingRateLimitError,
    TrackingRateLimiterUnavailableError,
)

MOCK_TRACKER = {
    "id": "trk_test123",
    "object": "Tracker",
    "mode": "test",
    "tracking_code": "FLOW1001",
    "carrier": "USPS",
    "status": "in_transit",
    "status_detail": "in_transit",
    "tracking_details": [],
    "public_url": "https://track.easypost.com/test",
}

MOCK_TRACKER_RESPONSE = {
    "trackers": [MOCK_TRACKER],
}


def test_tracking_client_with_api_key():

    def mock_handler(request: httpx.Request):

        assert request.url.path == "/v2/trackers"

        return httpx.Response(
            200,
            json={
                "trackers": [
                    {
                        "id": "trk_test123",
                        "tracking_code": "FLOW1001",
                        "carrier": "USPS",
                        "status": "in_transit",
                    }
                ]
            },
        )

    transport = httpx.MockTransport(mock_handler)

    with TrackingAPIClient(
        base_url="https://api.easypost.com/v2",
        api_key="test_api_key",
        transport=transport,
    ) as client:
        data = client.get_tracking_info("FLOW1001")

    assert data["id"] == "trk_test123"
    assert data["tracking_code"] == "FLOW1001"
    assert data["status"] == "in_transit"


def test_tracking_client_with_mock_transport():

    def mock_handler(request: httpx.Request):

        assert request.method == "GET"

        assert request.url.params["tracking_codes[]"] == "FLOW1001"

        return httpx.Response(
            200,
            json={
                "trackers": [
                    {
                        "tracking_code": "FLOW1001",
                        "status": "in_transit",
                        "tracking_details": [
                            {
                                "message": "Package is in transit",
                                "status": "in_transit",
                                "tracking_location": {
                                    "city": "Delhi",
                                    "state": "Delhi",
                                    "country": "India",
                                    "zip": "110001",
                                },
                            }
                        ],
                    }
                ]
            },
        )

    transport = httpx.MockTransport(mock_handler)

    with TrackingAPIClient(
        base_url="https://tracking.example.com",
        api_key="test_api_key",
        transport=transport,
    ) as client:
        data = client.get_tracking_info("FLOW1001")

    assert data["tracking_code"] == "FLOW1001"
    assert data["status"] == "in_transit"

    assert data["tracking_details"][0]["tracking_location"]["city"] == "Delhi"


def test_tracking_client_sends_api_key():

    def mock_handler(request: httpx.Request):

        expected_credentials = base64.b64encode(b"test_api_key:").decode()

        assert request.headers["Authorization"] == (f"Basic {expected_credentials}")

        return httpx.Response(
            200,
            json=MOCK_TRACKER_RESPONSE,
        )

    transport = httpx.MockTransport(mock_handler)

    with TrackingAPIClient(
        base_url="https://tracking.example.com",
        api_key="test_api_key",
        transport=transport,
    ) as client:
        data = client.get_tracking_info("FLOW1001")

    assert data["tracking_code"] == "FLOW1001"
    assert data["status"] == "in_transit"


def test_tracking_client_handles_server_error():

    def mock_handler(request: httpx.Request):
        return httpx.Response(
            500,
            json={"detail": "Internal server error"},
        )

    transport = httpx.MockTransport(mock_handler)

    with (
        TrackingAPIClient(
            base_url="https://tracking.example.com",
            api_key="test_api_key",
            transport=transport,
        ) as client,
        pytest.raises(TrackingAPIError) as exc_info,
    ):
        client.get_tracking_info("FLOW1001")

    assert "HTTP 500" in str(exc_info.value)


def test_tracking_client_handles_timeout():

    def mock_handler(request: httpx.Request):
        raise httpx.ReadTimeout(
            "Request timed out",
            request=request,
        )

    transport = httpx.MockTransport(mock_handler)

    with (
        TrackingAPIClient(
            base_url="https://tracking.example.com",
            api_key="test_api_key",
            transport=transport,
            max_retries=2,
            sleep_func=lambda delay: None,
        ) as client,
        pytest.raises(TrackingAPIError) as exc_info,
    ):
        client.get_tracking_info("FLOW1001")

    assert "timed out" in str(exc_info.value).lower()


def test_tracking_client_handles_connection_error():

    def mock_handler(request: httpx.Request):
        raise httpx.ConnectError(
            "Connection failed",
            request=request,
        )

    transport = httpx.MockTransport(mock_handler)

    with (
        TrackingAPIClient(
            base_url="https://tracking.example.com",
            api_key="test_api_key",
            transport=transport,
            max_retries=2,
            sleep_func=lambda delay: None,
        ) as client,
        pytest.raises(TrackingAPIError) as exc_info,
    ):
        client.get_tracking_info("FLOW1001")

    assert "Could not connect" in str(exc_info.value)


def test_tracking_client_retries_server_error():

    attempts = []
    delays = []

    def mock_handler(request: httpx.Request):
        attempts.append(1)

        if len(attempts) < 3:
            return httpx.Response(503)

        return httpx.Response(
            200,
            json=MOCK_TRACKER_RESPONSE,
        )

    transport = httpx.MockTransport(mock_handler)

    with TrackingAPIClient(
        base_url="https://tracking.example.com",
        api_key="test_api_key",
        transport=transport,
        max_retries=2,
        initial_retry_delay=1,
        sleep_func=delays.append,
    ) as client:
        data = client.get_tracking_info("FLOW1001")

    assert data["status"] == "in_transit"
    assert len(attempts) == 3
    assert delays == [1, 2]


def test_tracking_client_respects_retry_after():

    attempts = []
    delays = []

    delivered_response = {
        "trackers": [
            {
                "tracking_code": "FLOW1001",
                "status": "delivered",
                "tracking_details": [],
            }
        ]
    }

    def mock_handler(request: httpx.Request):
        attempts.append(1)

        if len(attempts) == 1:
            return httpx.Response(
                429,
                headers={"Retry-After": "5"},
            )

        return httpx.Response(
            200,
            json=delivered_response,
        )

    transport = httpx.MockTransport(mock_handler)

    with TrackingAPIClient(
        base_url="https://tracking.example.com",
        api_key="test_api_key",
        transport=transport,
        max_retries=2,
        sleep_func=delays.append,
    ) as client:
        data = client.get_tracking_info("FLOW1001")

    assert data["status"] == "delivered"
    assert data["tracking_code"] == "FLOW1001"

    assert len(attempts) == 2
    assert delays == [5]


def test_tracking_client_stops_after_max_retries():

    attempts = []
    delays = []

    def mock_handler(request: httpx.Request):
        attempts.append(1)

        return httpx.Response(503)

    transport = httpx.MockTransport(mock_handler)

    with (
        TrackingAPIClient(
            base_url="https://tracking.example.com",
            api_key="test_api_key",
            transport=transport,
            max_retries=2,
            sleep_func=delays.append,
        ) as client,
        pytest.raises(TrackingAPIError),
    ):
        client.get_tracking_info("FLOW1001")

    assert len(attempts) == 3
    assert delays == [1, 2]


from app.integrations.rate_limiter import FixedWindowRateLimiter


def test_tracking_client_respects_outbound_rate_limit():

    requests = []

    def mock_handler(request: httpx.Request):
        requests.append(request)

        return httpx.Response(
            200,
            json=MOCK_TRACKER_RESPONSE,
        )

    transport = httpx.MockTransport(mock_handler)

    limiter = FixedWindowRateLimiter(
        max_requests=1,
        window_seconds=60,
    )

    with TrackingAPIClient(
        base_url="https://tracking.example.com",
        api_key="test_api_key",
        transport=transport,
        rate_limiter=limiter,
    ) as client:
        first_response = client.get_tracking_info("FLOW1001")

        assert first_response["status"] == "in_transit"

        with pytest.raises(TrackingAPIError) as exc_info:
            client.get_tracking_info("FLOW1002")

    assert "rate limit exceeded" in str(exc_info.value).lower()

    # Only the first request reached the mock server.
    assert len(requests) == 1


from types import SimpleNamespace


def test_tracking_client_allows_request_with_redis_limiter():

    requests = []

    def mock_handler(request: httpx.Request):
        requests.append(request)

        return httpx.Response(
            200,
            json=MOCK_TRACKER_RESPONSE,
        )

    class FakeRedisLimiter:
        def acquire(self, identifier):
            assert identifier == "tracking_provider"

            return SimpleNamespace(
                allowed=True,
                remaining=4,
                retry_after=0,
            )

    transport = httpx.MockTransport(mock_handler)

    with TrackingAPIClient(
        base_url="https://tracking.example.com",
        transport=transport,
        redis_rate_limiter=FakeRedisLimiter(),
    ) as client:
        response = client.get_tracking_info("FLOW1001")

    assert response["status"] == "in_transit"
    assert len(requests) == 1


def test_tracking_client_rejects_request_when_redis_limit_exceeded():

    requests = []

    def mock_handler(request: httpx.Request):
        requests.append(request)

        return httpx.Response(
            200,
            json={"status": "in_transit"},
        )

    class FakeRedisLimiter:
        def acquire(self, identifier):
            return SimpleNamespace(
                allowed=False,
                remaining=0,
                retry_after=30,
            )

    transport = httpx.MockTransport(mock_handler)

    with (
        TrackingAPIClient(
            base_url="https://tracking.example.com",
            transport=transport,
            redis_rate_limiter=FakeRedisLimiter(),
        ) as client,
        pytest.raises(TrackingRateLimitError),
    ):
        client.get_tracking_info("FLOW1001")

    # The request must never reach the provider.
    assert len(requests) == 0


def test_tracking_client_handles_read_error():

    def mock_handler(request: httpx.Request):
        raise httpx.ReadError(
            "Connection interrupted",
            request=request,
        )

    transport = httpx.MockTransport(mock_handler)

    with (
        TrackingAPIClient(
            base_url="https://tracking.example.com",
            transport=transport,
            max_retries=0,
        ) as client,
        pytest.raises(TrackingAPIError) as exc_info,
    ):
        client.get_tracking_info("FLOW1001")

    assert "Could not communicate" in str(exc_info.value)


def test_tracking_client_handles_invalid_json():

    def mock_handler(request: httpx.Request):
        return httpx.Response(
            200,
            content=b"not valid json",
        )

    transport = httpx.MockTransport(mock_handler)

    with (
        TrackingAPIClient(
            base_url="https://tracking.example.com",
            transport=transport,
        ) as client,
        pytest.raises(TrackingAPIError) as exc_info,
    ):
        client.get_tracking_info("FLOW1001")

    assert "invalid JSON" in str(exc_info.value)


def test_create_tracker_successfully():
    def mock_handler(request: httpx.Request):
        assert request.method == "POST"
        assert request.url.path == "/v2/trackers"
        assert request.read() == (
            b'{"tracker":{"tracking_code":"FLOW1001","carrier":"USPS"}}'
        )

        return httpx.Response(
            201,
            json={"id": "trk_created", "tracking_code": "FLOW1001"},
        )

    transport = httpx.MockTransport(mock_handler)

    with TrackingAPIClient(
        base_url="https://tracking.example.com/v2",
        api_key="test_api_key",
        transport=transport,
    ) as client:
        result = client.create_tracker("FLOW1001", "USPS")

    assert result["id"] == "trk_created"


def test_create_tracker_without_carrier():
    def mock_handler(request: httpx.Request):
        assert request.read() == (b'{"tracker":{"tracking_code":"FLOW1001"}}')
        return httpx.Response(201, json={"id": "trk_created"})

    with TrackingAPIClient(
        base_url="https://tracking.example.com/v2",
        transport=httpx.MockTransport(mock_handler),
    ) as client:
        result = client.create_tracker("FLOW1001")

    assert result["id"] == "trk_created"


def test_create_tracker_handles_http_error():
    def mock_handler(request: httpx.Request):
        return httpx.Response(
            422,
            json={"error": "Invalid tracking number"},
        )

    with (
        TrackingAPIClient(
            base_url="https://tracking.example.com/v2",
            transport=httpx.MockTransport(mock_handler),
        ) as client,
        pytest.raises(TrackingAPIError, match="HTTP 422"),
    ):
        client.create_tracker("INVALID")


def test_create_tracker_handles_non_json_http_error():
    def mock_handler(request: httpx.Request):
        return httpx.Response(
            500,
            text="Internal server error",
        )

    with (
        TrackingAPIClient(
            base_url="https://tracking.example.com/v2",
            transport=httpx.MockTransport(mock_handler),
        ) as client,
        pytest.raises(
            TrackingAPIError,
            match="Internal server error",
        ),
    ):
        client.create_tracker("FLOW1001")


def test_create_tracker_handles_timeout():
    def mock_handler(request: httpx.Request):
        raise httpx.ReadTimeout(
            "Request timed out",
            request=request,
        )

    with (
        TrackingAPIClient(
            base_url="https://tracking.example.com/v2",
            transport=httpx.MockTransport(mock_handler),
        ) as client,
        pytest.raises(
            TrackingAPIError,
            match="timed out",
        ),
    ):
        client.create_tracker("FLOW1001")


def test_create_tracker_handles_connection_error():
    def mock_handler(request: httpx.Request):
        raise httpx.ConnectError(
            "Connection failed",
            request=request,
        )

    with (
        TrackingAPIClient(
            base_url="https://tracking.example.com/v2",
            transport=httpx.MockTransport(mock_handler),
        ) as client,
        pytest.raises(
            TrackingAPIError,
            match="Could not communicate",
        ),
    ):
        client.create_tracker("FLOW1001")


def test_create_tracker_handles_invalid_json():
    def mock_handler(request: httpx.Request):
        return httpx.Response(
            201,
            content=b"invalid json",
        )

    with (
        TrackingAPIClient(
            base_url="https://tracking.example.com/v2",
            transport=httpx.MockTransport(mock_handler),
        ) as client,
        pytest.raises(
            TrackingAPIError,
            match="invalid JSON",
        ),
    ):
        client.create_tracker("FLOW1001")


def test_retry_delay_uses_exponential_backoff_for_invalid_header():
    with TrackingAPIClient(
        base_url="https://tracking.example.com",
        initial_retry_delay=2,
        max_retry_delay=10,
    ) as client:
        response = httpx.Response(
            503,
            headers={"Retry-After": "invalid"},
        )

        assert client._get_retry_delay(response, 1) == 2
        assert client._get_retry_delay(response, 2) == 4


def test_retry_delay_uses_backoff_for_negative_header():
    with TrackingAPIClient(
        base_url="https://tracking.example.com",
        initial_retry_delay=2,
    ) as client:
        response = httpx.Response(
            503,
            headers={"Retry-After": "-5"},
        )

        assert client._get_retry_delay(response, 1) == 2


def test_retry_delay_stops_when_retry_after_exceeds_maximum():
    with TrackingAPIClient(
        base_url="https://tracking.example.com",
        max_retry_delay=10,
    ) as client:
        response = httpx.Response(
            429,
            headers={"Retry-After": "60"},
        )

        assert client._get_retry_delay(response, 1) is None


def test_retry_delay_caps_exponential_backoff():
    with TrackingAPIClient(
        base_url="https://tracking.example.com",
        initial_retry_delay=5,
        max_retry_delay=10,
    ) as client:
        response = httpx.Response(503)

        assert client._get_retry_delay(response, 1) == 5
        assert client._get_retry_delay(response, 2) == 10
        assert client._get_retry_delay(response, 3) == 10


def test_retry_delay_accepts_zero_retry_after():
    with TrackingAPIClient(
        base_url="https://tracking.example.com",
    ) as client:
        response = httpx.Response(
            429,
            headers={"Retry-After": "0"},
        )

        assert client._get_retry_delay(response, 1) == 0


@pytest.mark.parametrize(
    ("response_data", "expected_message"),
    [
        (
            ["unexpected", "list"],
            "unexpected response",
        ),
        (
            {"trackers": None},
            "invalid trackers list",
        ),
        (
            {"trackers": "invalid"},
            "invalid trackers list",
        ),
        (
            {"trackers": []},
            "No tracker found",
        ),
        (
            {"trackers": [{"tracking_code": "OTHER-TRACKER"}]},
            "No tracker found",
        ),
        (
            {
                "trackers": [
                    "invalid tracker",
                    {"tracking_code": "OTHER-TRACKER"},
                ]
            },
            "No tracker found",
        ),
    ],
)
def test_tracking_client_rejects_malformed_tracker_responses(
    response_data,
    expected_message,
):
    def mock_handler(request: httpx.Request):
        return httpx.Response(200, json=response_data)

    with (
        TrackingAPIClient(
            base_url="https://tracking.example.com",
            transport=httpx.MockTransport(mock_handler),
        ) as client,
        pytest.raises(
            TrackingAPIError,
            match=expected_message,
        ),
    ):
        client.get_tracking_info("FLOW1001")


def test_tracking_client_does_not_retry_non_retryable_http_error():
    attempts = []

    def mock_handler(request: httpx.Request):
        attempts.append(1)
        return httpx.Response(400)

    with (
        TrackingAPIClient(
            base_url="https://tracking.example.com",
            transport=httpx.MockTransport(mock_handler),
            max_retries=2,
            sleep_func=lambda delay: None,
        ) as client,
        pytest.raises(TrackingAPIError, match="HTTP 400"),
    ):
        client.get_tracking_info("FLOW1001")

    assert len(attempts) == 1


def test_tracking_client_stops_when_retry_after_exceeds_maximum():
    attempts = []

    def mock_handler(request: httpx.Request):
        attempts.append(1)
        return httpx.Response(
            429,
            headers={"Retry-After": "60"},
        )

    with (
        TrackingAPIClient(
            base_url="https://tracking.example.com",
            transport=httpx.MockTransport(mock_handler),
            max_retries=2,
            max_retry_delay=10,
            sleep_func=lambda delay: None,
        ) as client,
        pytest.raises(TrackingAPIError, match="HTTP 429"),
    ):
        client.get_tracking_info("FLOW1001")

    assert len(attempts) == 1


def test_tracking_client_handles_redis_rate_limiter_failure():
    class BrokenRedisLimiter:
        def acquire(self, identifier):
            raise redis.RedisError("Redis connection failed")

    with (
        TrackingAPIClient(
            base_url="https://tracking.example.com",
            redis_rate_limiter=BrokenRedisLimiter(),
        ) as client,
        pytest.raises(
            TrackingRateLimiterUnavailableError,
            match="rate limiter is unavailable",
        ),
    ):
        client._check_rate_limit()
