from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    JSON,
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.company import Company


class Shipment(Base):
    __tablename__ = "shipments"

    __table_args__ = (
        UniqueConstraint(
            "company_id",
            "tracking_number",
            name="uq_shipments_company_tracking",
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True,
    )

    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # FlowPilot shipment information
    tracking_number: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
    )

    origin: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    destination: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
    )

    # FlowPilot's internal shipment status
    status: Mapped[str] = mapped_column(
        String(30),
        default="pending",
        nullable=False,
    )

    estimated_delivery: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    # EasyPost integration
    carrier: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    easypost_tracker_id: Mapped[str | None] = mapped_column(
        String(100),
        unique=True,
        nullable=True,
        index=True,
    )

    provider_status: Mapped[str | None] = mapped_column(
        String(50),
        nullable=True,
    )

    provider_status_detail: Mapped[str | None] = mapped_column(
        String(100),
        nullable=True,
    )

    tracking_url: Mapped[str | None] = mapped_column(
        String(500),
        nullable=True,
    )

    provider_estimated_delivery: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    tracking_details: Mapped[list[dict] | None] = mapped_column(
        JSON,
        nullable=True,
    )

    last_tracking_sync_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        nullable=True,
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )

    company: Mapped[Company] = relationship(
        back_populates="shipments",
    )
