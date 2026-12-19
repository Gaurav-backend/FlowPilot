from easypost.errors import SignatureVerificationError
from easypost.util import validate_webhook
from fastapi import APIRouter, HTTPException, Request, status
from kombu.exceptions import OperationalError

from app.core.config import settings
from app.tasks.shipment_tasks import process_easypost_webhook_task

router = APIRouter(
    prefix="/webhooks",
    tags=["Webhooks"],
)


@router.post(
    "/easypost",
    status_code=status.HTTP_202_ACCEPTED,
)
async def receive_easypost_webhook(request: Request):

    # 1. Check webhook configuration.
    if settings.easypost_webhook_secret is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Webhook secret is not configured",
        )

    # 2. Read original request body.
    raw_body = await request.body()

    # 3. Get webhook secret.
    webhook_secret = settings.easypost_webhook_secret.get_secret_value()

    # 4. Verify EasyPost signature.
    try:
        event = validate_webhook(
            event_body=raw_body,
            headers={
                "X-Hmac-Signature": request.headers.get(
                    "X-Hmac-Signature",
                    "",
                )
            },
            webhook_secret=webhook_secret,
        )

    except SignatureVerificationError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid EasyPost webhook signature",
        ) from exc

    except (ValueError, TypeError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid webhook payload",
        ) from exc

    # 5. Send verified event to Celery.
    try:
        task = process_easypost_webhook_task.delay(event)

    except OperationalError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Background processing service unavailable",
        ) from exc

    # 6. Acknowledge successful task submission.
    return {
        "accepted": True,
        "message": "Webhook queued for background processing",
        "task_id": task.id,
        "event_id": event.get("id"),
        "event_type": event.get("description"),
    }
