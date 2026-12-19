from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class EasyPostTrackerEventData(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    object: str = "Tracker"
    tracking_code: str
    status: str
    status_detail: str | None = None
    carrier: str | None = None
    public_url: str | None = None
    est_delivery_date: str | None = None
    tracking_details: list[dict[str, Any]] = Field(default_factory=list)


class EasyPostWebhookEvent(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str
    object: str
    description: str
    result: EasyPostTrackerEventData
