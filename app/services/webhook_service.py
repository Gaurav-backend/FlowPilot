from datetime import UTC, datetime
from typing import Any

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.integrations.cache import (
    delete_cache,
    delete_cache_pattern,
)
from app.repositories import (
    shipment_repository,
    webhook_repository,
)

# Map EasyPost statuses to FlowPilot's internal shipment statuses.
# Unknown provider statuses will not overwrite the internal status.
EASYPOST_STATUS_MAP = {
    "pre_transit": "pending",
    "in_transit": "in_transit",
    "out_for_delivery": "out_for_delivery",
    "delivered": "delivered",
    "failure": "failed",
    "error": "failed",
    "return_to_sender": "failed",
    "cancelled": "cancelled",
    "available_for_pickup": "in_transit",
}


def _parse_datetime(value: Any) -> datetime | None:
    """Convert an EasyPost date string into a Python datetime."""

    if not value:
        return None

    if isinstance(value, datetime):
        return value

    if not isinstance(value, str):
        return None

    try:
        return datetime.fromisoformat(value)
    except ValueError:
        return None


def _duplicate_event_result(event_id: str) -> dict:
    return {
        "processed": False,
        "duplicate": True,
        "message": "Duplicate webhook event ignored",
        "event_id": event_id,
    }


def process_easypost_webhook(
    db: Session,
    event: dict,
) -> dict:
    """
    Process a verified EasyPost webhook event.

    Provides idempotency using the unique EasyPost event ID.
    Shipment updates and event records share one transaction.
    """

    if not isinstance(event, dict):
        raise TypeError("Invalid EasyPost event")

    event_id = event.get("id")
    event_type = event.get("description")

    # Validate event ID.
    if not isinstance(event_id, str) or not event_id.strip():
        raise ValueError("EasyPost event ID is required")

    if len(event_id) > 100:
        raise ValueError("EasyPost event ID is too long")

    # Validate event type.
    if not isinstance(event_type, str) or not event_type.strip():
        raise ValueError("EasyPost event type is required")

    if len(event_type) > 100:
        raise ValueError("EasyPost event type is too long")

    # 1. Check whether this event was already processed.
    existing_event = webhook_repository.get_webhook_event(
        db=db,
        event_id=event_id,
    )

    if existing_event is not None:
        return _duplicate_event_result(event_id)

    # 2. Register the event before processing.
    try:
        webhook_event = webhook_repository.create_webhook_event(
            db=db,
            event_id=event_id,
            event_type=event_type,
        )

    except IntegrityError:
        # Another concurrent request may have inserted this ID.
        db.rollback()

        existing_event = webhook_repository.get_webhook_event(
            db=db,
            event_id=event_id,
        )

        if existing_event is not None:
            return _duplicate_event_result(event_id)

        raise

    try:
        # 3. Ignore unrelated event types.
        if event_type != "tracker.updated":
            webhook_event.status = "ignored"
            webhook_event.processed_at = datetime.now(UTC)

            db.commit()

            return {
                "processed": False,
                "duplicate": False,
                "message": "Event type ignored",
            }

        # 4. Extract tracker information.
        tracker = event.get("result")

        if not isinstance(tracker, dict):
            raise TypeError("Invalid EasyPost tracker data")

        tracker_id = tracker.get("id")

        if not isinstance(tracker_id, str) or not tracker_id.strip():
            raise ValueError("EasyPost tracker ID is missing")

        # 5. Find matching shipment.
        shipment = shipment_repository.get_shipment_by_easypost_tracker_id(
            db=db,
            easypost_tracker_id=tracker_id,
        )

        if shipment is None:
            webhook_event.status = "ignored"
            webhook_event.processed_at = datetime.now(UTC)

            db.commit()

            return {
                "processed": False,
                "duplicate": False,
                "message": "No matching shipment found",
            }

        # 6. Map EasyPost fields to shipment fields.
        field_mapping = {
            "carrier": "carrier",
            "status": "provider_status",
            "status_detail": "provider_status_detail",
            "public_url": "tracking_url",
            "tracking_details": "tracking_details",
        }

        update_data = {
            shipment_field: tracker[easypost_field]
            for easypost_field, shipment_field in field_mapping.items()
            if easypost_field in tracker
        }

        # 7. Update estimated delivery.
        if "est_delivery_date" in tracker:
            update_data["provider_estimated_delivery"] = _parse_datetime(
                tracker["est_delivery_date"]
            )

        # 8. Map provider status.
        provider_status = tracker.get("status")

        internal_status = (
            EASYPOST_STATUS_MAP.get(provider_status)
            if isinstance(provider_status, str)
            else None
        )

        if internal_status is not None:
            update_data["status"] = internal_status

        # 9. Update shipment.
        if update_data:
            shipment_repository.update_shipment(
                db=db,
                shipment=shipment,
                update_data=update_data,
            )

        shipment.last_tracking_sync_at = datetime.now(UTC)

        # 10. Mark event as processed.
        webhook_event.status = "processed"
        webhook_event.processed_at = datetime.now(UTC)

        # 11. Commit both changes together.
        db.commit()
        db.refresh(shipment)

        # 12. Invalidate Redis caches after successful commit.
        delete_cache(f"flowpilot:shipment:{shipment.company_id}:{shipment.id}")

        delete_cache_pattern(f"flowpilot:shipments:{shipment.company_id}:*")

        return {
            "processed": True,
            "duplicate": False,
            "message": "Shipment tracking information updated",
            "shipment_id": shipment.id,
            "tracking_number": shipment.tracking_number,
            "provider_status": shipment.provider_status,
            "shipment_status": shipment.status,
        }

    except Exception:
        db.rollback()
        raise
