import hashlib
import hmac
import json
from unittest.mock import Mock, patch

from app.core.config import settings


@patch("app.api.v1.endpoints.webhooks.process_easypost_webhook_task")
def test_easypost_webhook_accepts_valid_signature(
    mock_task,
    client,
):
    secret = settings.easypost_webhook_secret.get_secret_value()

    payload = {
        "id": "evt_test_123",
        "object": "Event",
        "description": "tracker.updated",
        "result": {
            "id": "trk_test_123",
            "object": "Tracker",
            "tracking_code": "FLOW1001",
            "status": "in_transit",
            "status_detail": "departed_facility",
            "carrier": "USPS",
            "public_url": "https://example.com/tracking",
            "tracking_details": [],
        },
    }

    raw_body = json.dumps(payload).encode("utf-8")

    digest = hmac.new(
        secret.encode("utf-8"),
        raw_body,
        hashlib.sha256,
    ).hexdigest()

    signature = f"hmac-sha256-hex={digest}"

    mock_task.delay.return_value = Mock(id="test-celery-task-123")

    response = client.post(
        "/api/v1/webhooks/easypost",
        content=raw_body,
        headers={
            "Content-Type": "application/json",
            "X-Hmac-Signature": signature,
        },
    )

    assert response.status_code == 202

    data = response.json()

    assert data["accepted"] is True
    assert data["task_id"] == "test-celery-task-123"
    assert data["event_id"] == "evt_test_123"
    assert data["event_type"] == "tracker.updated"

    mock_task.delay.assert_called_once()

    queued_event = mock_task.delay.call_args.args[0]

    assert queued_event["id"] == "evt_test_123"
    assert queued_event["description"] == "tracker.updated"


def test_easypost_webhook_rejects_invalid_signature(client):
    response = client.post(
        "/api/v1/webhooks/easypost",
        content=b'{"id": "evt_fake"}',
        headers={
            "Content-Type": "application/json",
            "X-Hmac-Signature": "invalid-signature",
        },
    )

    assert response.status_code == 401
