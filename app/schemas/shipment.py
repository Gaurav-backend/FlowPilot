from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ShipmentStatus = Literal[
    "pending",
    "picked_up",
    "in_transit",
    "out_for_delivery",
    "delivered",
    "failed",
    "cancelled",
]


class ShipmentCreate(BaseModel):
    """Validate incoming shipment creation data."""

    model_config = ConfigDict(extra="forbid")

    tracking_number: str = Field(
        min_length=1,
        max_length=100,
    )

    origin: str = Field(
        min_length=1,
        max_length=255,
    )

    destination: str = Field(
        min_length=1,
        max_length=255,
    )

    estimated_delivery: datetime | None = None


class ShipmentUpdate(BaseModel):
    """Validate shipment update data."""

    model_config = ConfigDict(extra="forbid")

    tracking_number: str | None = Field(
        default=None,
        min_length=1,
        max_length=100,
    )

    origin: str | None = Field(
        default=None,
        min_length=1,
        max_length=255,
    )

    destination: str | None = Field(
        default=None,
        min_length=1,
        max_length=255,
    )

    status: ShipmentStatus | None = None

    estimated_delivery: datetime | None = None


class ShipmentResponse(BaseModel):
    """Control the shipment data returned by the API."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    tracking_number: str
    origin: str
    destination: str
    status: ShipmentStatus
    estimated_delivery: datetime | None
    created_at: datetime
