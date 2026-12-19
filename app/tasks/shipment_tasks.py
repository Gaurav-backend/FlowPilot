from typing import Any

from sqlalchemy.exc import SQLAlchemyError

from app.db.session import SessionLocal
from app.services.webhook_service import process_easypost_webhook
from app.tasks.celery_app import celery_app


@celery_app.task(
    name="flowpilot.tasks.process_easypost_webhook",
    autoretry_for=(SQLAlchemyError,),
    max_retries=5,
    retry_backoff=True,
    retry_backoff_max=300,
    retry_jitter=True,
)
def process_easypost_webhook_task(
    event: dict[str, Any],
) -> dict[str, Any]:
    """
    Process a verified EasyPost webhook in a Celery worker.

    Each task execution gets its own database session.
    """

    db = SessionLocal()

    try:
        result = process_easypost_webhook(
            db=db,
            event=event,
        )

        return result

    finally:
        db.close()
