import hashlib
import hmac
import json
import unicodedata

import httpx

from app.core.config import settings

# Use your configured webhook secret.
secret = settings.easypost_webhook_secret.get_secret_value()

# Sample webhook event.
# The tracker ID can be changed to an actual shipment tracker ID.
event = {
    "id": "evt_local_signature_test",
    "description": "tracker.updated",
    "result": {
        "id": "trk_local_signature_test",
        "status": "in_transit",
    },
}

# Serialize the event exactly once.
body = json.dumps(
    event,
    separators=(",", ":"),
    ensure_ascii=False,
).encode("utf-8")

# Match EasyPost's SDK secret normalization.
normalized_secret = unicodedata.normalize(
    "NFKD",
    secret,
).encode("utf-8")

# Generate the signature using the exact body bytes.
digest = hmac.new(
    key=normalized_secret,
    msg=body,
    digestmod=hashlib.sha256,
).hexdigest()

signature = f"hmac-sha256-hex={digest}"

headers = {
    "Content-Type": "application/json",
    "X-Hmac-Signature": signature,
}

response = httpx.post(
    "http://127.0.0.1:8000/api/v1/webhooks/easypost",
    content=body,
    headers=headers,
    timeout=10.0,
)

print("HTTP status:", response.status_code)
print("Response:", response.text)
