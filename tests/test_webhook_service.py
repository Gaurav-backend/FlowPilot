from datetime import UTC
from uuid import uuid4

import pytest
from sqlalchemy import func, select

from app.models.company import Company
from app.models.webhook_event import WebhookEvent
from app.repositories import shipment_repository
from app.services import webhook_service
from app.services.webhook_service import (
    EASYPOST_STATUS_MAP,
    _parse_datetime,
    process_easypost_webhook,
)

# --------------------------------------------------
# Fixtures and helpers
# --------------------------------------------------


@pytest.fixture
def company(db_session):
    company = Company(
        name="Webhook Test Company",
        slug=f"webhook-test-{uuid4().hex[:10]}",
    )

    db_session.add(company)
    db_session.flush()

    return company


@pytest.fixture
def shipment(db_session, company):
    shipment = shipment_repository.create_shipment(
        db=db_session,
        company_id=company.id,
        tracking_number=f"TEST-{uuid4().hex[:12]}",
        origin="Delhi, India",
        destination="Mumbai, India",
    )

    shipment.easypost_tracker_id = f"trk_{uuid4().hex}"

    db_session.flush()

    return shipment


def make_event(
    event_id=None,
    event_type="tracker.updated",
    tracker=None,
):
    if event_id is None:
        event_id = f"evt_{uuid4().hex}"

    if tracker is None:
        tracker = {
            "id": "trk_test_123",
            "tracking_code": "FLOW1001",
            "carrier": "USPS",
            "status": "in_transit",
            "status_detail": "departed_facility",
            "public_url": "https://example.com/tracking",
            "tracking_details": [],
        }

    return {
        "id": event_id,
        "object": "Event",
        "description": event_type,
        "result": tracker,
    }


def get_webhook_event(db_session, event_id):
    return db_session.get(WebhookEvent, event_id)


def count_webhook_events(db_session):
    return db_session.scalar(select(func.count()).select_from(WebhookEvent))


# --------------------------------------------------
# 1. Successful webhook processing
# --------------------------------------------------


def test_process_valid_tracker_update(
    db_session,
    shipment,
    monkeypatch,
):
    deleted_keys = []
    deleted_patterns = []

    monkeypatch.setattr(
        webhook_service,
        "delete_cache",
        lambda key: deleted_keys.append(key),
    )

    monkeypatch.setattr(
        webhook_service,
        "delete_cache_pattern",
        lambda pattern: deleted_patterns.append(pattern),
    )

    tracker = {
        "id": shipment.easypost_tracker_id,
        "tracking_code": shipment.tracking_number,
        "carrier": "USPS",
        "status": "in_transit",
        "status_detail": "departed_facility",
        "public_url": "https://example.com/tracking",
        "tracking_details": [],
        "est_delivery_date": "2026-11-15T10:00:00Z",
    }

    event = make_event(tracker=tracker)

    result = process_easypost_webhook(
        db=db_session,
        event=event,
    )

    db_session.refresh(shipment)

    assert result["processed"] is True
    assert result["duplicate"] is False

    assert result["shipment_id"] == shipment.id

    assert shipment.carrier == "USPS"
    assert shipment.provider_status == "in_transit"
    assert shipment.provider_status_detail == "departed_facility"
    assert shipment.status == "in_transit"

    assert shipment.tracking_url == "https://example.com/tracking"

    assert shipment.last_tracking_sync_at is not None

    webhook_event = get_webhook_event(
        db_session,
        event["id"],
    )

    assert webhook_event is not None
    assert webhook_event.status == "processed"
    assert webhook_event.processed_at is not None

    # Verify individual shipment cache invalidation.
    assert deleted_keys == [f"flowpilot:shipment:{shipment.company_id}:{shipment.id}"]

    # Verify company shipment-list cache invalidation.
    assert deleted_patterns == [f"flowpilot:shipments:{shipment.company_id}:*"]


# --------------------------------------------------
# 2. Event validation
# --------------------------------------------------


def test_rejects_non_dictionary_event(db_session):

    with pytest.raises(
        TypeError,
        match="Invalid EasyPost event",
    ):
        process_easypost_webhook(
            db_session,
            event="invalid",
        )


def test_rejects_missing_event_id(db_session):

    event = {
        "description": "tracker.updated",
    }

    with pytest.raises(
        ValueError,
        match="EasyPost event ID is required",
    ):
        process_easypost_webhook(db_session, event)


def test_rejects_empty_event_id(db_session):

    event = make_event(event_id=" ")

    with pytest.raises(
        ValueError,
        match="EasyPost event ID is required",
    ):
        process_easypost_webhook(db_session, event)


def test_rejects_missing_event_type(db_session):

    event = {
        "id": "evt_missing_type",
    }

    with pytest.raises(
        ValueError,
        match="EasyPost event type is required",
    ):
        process_easypost_webhook(db_session, event)


def test_rejects_empty_event_type(db_session):

    event = make_event(event_type=" ")

    with pytest.raises(
        ValueError,
        match="EasyPost event type is required",
    ):
        process_easypost_webhook(db_session, event)


def test_rejects_event_id_longer_than_100_characters(db_session):

    event = make_event(event_id="e" * 101)

    with pytest.raises(
        ValueError,
        match="EasyPost event ID is too long",
    ):
        process_easypost_webhook(db_session, event)


def test_rejects_event_type_longer_than_100_characters(db_session):

    event = make_event(event_type="t" * 101)

    with pytest.raises(
        ValueError,
        match="EasyPost event type is too long",
    ):
        process_easypost_webhook(db_session, event)


# --------------------------------------------------
# 3. Event filtering
# --------------------------------------------------


def test_ignores_unrelated_event_type(db_session):

    event = make_event(
        event_type="shipment.created",
    )

    result = process_easypost_webhook(
        db_session,
        event,
    )

    assert result["processed"] is False
    assert result["duplicate"] is False

    assert result["message"] == "Event type ignored"

    webhook_event = get_webhook_event(
        db_session,
        event["id"],
    )

    assert webhook_event.status == "ignored"
    assert webhook_event.processed_at is not None


# --------------------------------------------------
# 4. Tracker validation
# --------------------------------------------------


def test_rejects_invalid_tracker_data(db_session):

    event = make_event(tracker="invalid")

    with pytest.raises(
        TypeError,
        match="Invalid EasyPost tracker data",
    ):
        process_easypost_webhook(db_session, event)

    assert (
        get_webhook_event(
            db_session,
            event["id"],
        )
        is None
    )


def test_rejects_missing_tracker_id(db_session):

    event = make_event(
        tracker={
            "status": "in_transit",
        }
    )

    with pytest.raises(
        ValueError,
        match="EasyPost tracker ID is missing",
    ):
        process_easypost_webhook(db_session, event)

    assert (
        get_webhook_event(
            db_session,
            event["id"],
        )
        is None
    )


# --------------------------------------------------
# 5. Shipment lookup
# --------------------------------------------------


def test_handles_unknown_shipment(db_session):

    event = make_event(
        tracker={
            "id": "trk_unknown_123",
            "status": "in_transit",
        }
    )

    result = process_easypost_webhook(
        db_session,
        event,
    )

    assert result["processed"] is False
    assert result["duplicate"] is False

    assert result["message"] == "No matching shipment found"

    webhook_event = get_webhook_event(
        db_session,
        event["id"],
    )

    assert webhook_event.status == "ignored"
    assert webhook_event.processed_at is not None


# --------------------------------------------------
# 6. Duplicate event protection
# --------------------------------------------------


def test_ignores_duplicate_webhook_event(db_session, shipment):

    event_id = "evt_duplicate_test"

    event = make_event(
        event_id=event_id,
        tracker={
            "id": shipment.easypost_tracker_id,
            "status": "in_transit",
        },
    )

    first_result = process_easypost_webhook(
        db_session,
        event,
    )

    second_result = process_easypost_webhook(
        db_session,
        event,
    )

    assert first_result["processed"] is True

    assert second_result["processed"] is False
    assert second_result["duplicate"] is True

    assert second_result["event_id"] == event_id

    assert second_result["message"] == "Duplicate webhook event ignored"

    assert count_webhook_events(db_session) == 1


# --------------------------------------------------
# 7. Provider status mapping
# --------------------------------------------------


@pytest.mark.parametrize(
    ("provider_status", "expected_status"),
    list(EASYPOST_STATUS_MAP.items()),
)
def test_maps_easypost_statuses_correctly(
    db_session,
    shipment,
    provider_status,
    expected_status,
):

    event = make_event(
        tracker={
            "id": shipment.easypost_tracker_id,
            "status": provider_status,
        }
    )

    result = process_easypost_webhook(
        db_session,
        event,
    )

    db_session.refresh(shipment)

    assert result["processed"] is True
    assert shipment.provider_status == provider_status
    assert shipment.status == expected_status


def test_unknown_provider_status_does_not_change_internal_status(
    db_session,
    shipment,
):

    original_status = shipment.status

    event = make_event(
        tracker={
            "id": shipment.easypost_tracker_id,
            "status": "custom_unknown_status",
        }
    )

    process_easypost_webhook(
        db_session,
        event,
    )

    db_session.refresh(shipment)

    assert shipment.provider_status == "custom_unknown_status"

    assert shipment.status == original_status


# --------------------------------------------------
# 8. Date parsing
# --------------------------------------------------


def test_parse_datetime_with_utc_timezone():

    result = _parse_datetime("2026-11-15T10:00:00Z")

    assert result is not None
    assert result.utcoffset().total_seconds() == 0


def test_parse_datetime_with_existing_datetime():

    from datetime import datetime

    original = datetime.now(UTC)

    result = _parse_datetime(original)

    assert result is original


def test_parse_datetime_returns_none_for_invalid_value():

    assert _parse_datetime("invalid-date") is None


def test_parse_datetime_returns_none_for_empty_value():

    assert _parse_datetime(None) is None
    assert _parse_datetime("") is None


# --------------------------------------------------
# 9. Transaction rollback
# --------------------------------------------------


def test_rolls_back_when_shipment_update_fails(
    db_session,
    shipment,
    monkeypatch,
):
    shipment_id = shipment.id

    db_session.commit()

    event = make_event(
        tracker={
            "id": shipment.easypost_tracker_id,
            "status": "delivered",
        }
    )

    original_update = webhook_service.shipment_repository.update_shipment

    def update_then_fail(**kwargs):
        original_update(**kwargs)
        raise RuntimeError("Simulated database failure")

    monkeypatch.setattr(
        webhook_service.shipment_repository,
        "update_shipment",
        update_then_fail,
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated database failure",
    ):
        process_easypost_webhook(
            db_session,
            event,
        )

    db_session.expire_all()

    assert (
        get_webhook_event(
            db_session,
            event["id"],
        )
        is None
    )

    refreshed_shipment = db_session.get(
        type(shipment),
        shipment_id,
    )

    assert refreshed_shipment is not None

    assert refreshed_shipment.status == "pending"

    assert refreshed_shipment.provider_status is None
