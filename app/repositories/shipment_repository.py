from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.shipment import Shipment


def create_shipment(
    db: Session,
    company_id: int,
    tracking_number: str,
    origin: str,
    destination: str,
    estimated_delivery=None,
) -> Shipment:

    shipment = Shipment(
        company_id=company_id,
        tracking_number=tracking_number,
        origin=origin,
        destination=destination,
        estimated_delivery=estimated_delivery,
        status="pending",
    )

    db.add(shipment)
    db.flush()
    db.refresh(shipment)

    return shipment


def get_shipment_by_id(
    db: Session,
    shipment_id: int,
    company_id: int,
) -> Shipment | None:

    statement = select(Shipment).where(
        Shipment.id == shipment_id,
        Shipment.company_id == company_id,
    )

    return db.scalar(statement)


def get_shipments_by_company(
    db: Session,
    company_id: int,
    status: str | None = None,
    skip: int = 0,
    limit: int = 20,
    sort_by: str = "created_at",
    sort_order: str = "desc",
):
    sort_columns = {
        "created_at": Shipment.created_at,
        "tracking_number": Shipment.tracking_number,
        "status": Shipment.status,
        "estimated_delivery": Shipment.estimated_delivery,
    }

    sort_column = sort_columns[sort_by]

    if sort_column is None:
        raise ValueError("Invalid shipment sort field")

    if sort_order not in {"asc", "desc"}:
        raise ValueError("Invalid sort order")

    statement = select(Shipment).where(Shipment.company_id == company_id)

    if status is not None:
        statement = statement.where(Shipment.status == status)

    if sort_order == "asc":
        statement = statement.order_by(
            sort_column.asc(),
            Shipment.id.asc(),
        )
    else:
        statement = statement.order_by(
            sort_column.desc(),
            Shipment.id.desc(),
        )

    statement = statement.offset(skip).limit(limit)

    return list(db.scalars(statement).all())


def update_shipment(
    db: Session,
    shipment: Shipment,
    update_data: dict,
) -> Shipment:

    for field, value in update_data.items():
        setattr(shipment, field, value)

    db.flush()
    db.refresh(shipment)

    return shipment


def delete_shipment(
    db: Session,
    shipment: Shipment,
) -> None:

    db.delete(shipment)
    db.flush()


def get_shipment_by_easypost_tracker_id(
    db: Session,
    easypost_tracker_id: str,
) -> Shipment | None:
    statement = select(Shipment).where(
        Shipment.easypost_tracker_id == easypost_tracker_id
    )

    return db.scalar(statement)
