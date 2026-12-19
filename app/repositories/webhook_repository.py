from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.webhook_event import WebhookEvent


def get_webhook_event(
    db: Session,
    event_id: str,
) -> WebhookEvent | None:

    statement = select(WebhookEvent).where(WebhookEvent.event_id == event_id)

    return db.scalar(statement)


def create_webhook_event(
    db: Session,
    event_id: str,
    event_type: str,
) -> WebhookEvent:

    webhook_event = WebhookEvent(
        event_id=event_id,
        event_type=event_type,
        status="received",
    )

    db.add(webhook_event)
    db.flush()

    return webhook_event
