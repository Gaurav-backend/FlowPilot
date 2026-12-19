from datetime import datetime
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.integrations.cache import (
    delete_cache,
    delete_cache_pattern,
    get_cache,
    set_cache,
)
from app.repositories import (
    company_repository,
    shipment_repository,
)
from app.schemas.shipment import ShipmentCreate, ShipmentResponse, ShipmentUpdate
from app.schemas.webhook import EasyPostTrackerEventData


def _shipment_cache_key(
    company_id: int,
    shipment_id: int,
) -> str:
    return f"flowpilot:shipment:{company_id}:{shipment_id}"


def _shipment_list_cache_key(
    company_id: int,
    shipment_status: str | None,
    skip: int,
    limit: int,
    sort_by: str,
    sort_order: str,
) -> str:

    status_value = shipment_status or "all"

    return (
        f"flowpilot:shipments:"
        f"{company_id}:"
        f"{status_value}:"
        f"{skip}:"
        f"{limit}:"
        f"{sort_by}:"
        f"{sort_order}"
    )


def _handle_integrity_error(exc: IntegrityError) -> None:
    """
    Convert the shipment tracking-number unique constraint
    violation into an HTTP 409 response.

    Re-raise unrelated database errors.
    """

    original_error = exc.orig
    diagnostic = getattr(original_error, "diag", None)

    constraint_name = getattr(
        diagnostic,
        "constraint_name",
        None,
    )

    if constraint_name == "uq_shipments_company_tracking":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Tracking number already exists for this company",
        ) from exc

    raise exc


def create_shipment(
    db: Session,
    company_id: int,
    shipment_data: ShipmentCreate,
):
    """
    Create a shipment for an existing company.
    """

    company = company_repository.get_company_by_id(
        db,
        company_id,
    )

    if company is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Company not found",
        )

    try:
        shipment = shipment_repository.create_shipment(
            db=db,
            company_id=company_id,
            tracking_number=shipment_data.tracking_number,
            origin=shipment_data.origin,
            destination=shipment_data.destination,
            estimated_delivery=shipment_data.estimated_delivery,
        )

        db.commit()
        db.refresh(shipment)

        delete_cache_pattern(f"flowpilot:shipments:{company_id}:*")

        return shipment

    except IntegrityError as exc:
        db.rollback()
        _handle_integrity_error(exc)


def get_company_shipments(
    db: Session,
    company_id: int,
    shipment_status: str | None = None,
    skip: int = 0,
    limit: int = 20,
    sort_by: str = "created_at",
    sort_order: str = "desc",
):
    # Verify that the company exists.
    company = company_repository.get_company_by_id(
        db,
        company_id,
    )

    if company is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Company not found",
        )

    # Generate a unique key for these query parameters.
    cache_key = _shipment_list_cache_key(
        company_id=company_id,
        shipment_status=shipment_status,
        skip=skip,
        limit=limit,
        sort_by=sort_by,
        sort_order=sort_order,
    )

    # Step 1: Check Redis.
    cached_shipments = get_cache(cache_key)

    if cached_shipments is not None:
        return [ShipmentResponse.model_validate(item) for item in cached_shipments]

    # Step 2: Cache miss — query PostgreSQL.
    shipments = shipment_repository.get_shipments_by_company(
        db=db,
        company_id=company_id,
        status=shipment_status,
        skip=skip,
        limit=limit,
        sort_by=sort_by,
        sort_order=sort_order,
    )

    # Step 3: Convert database models into JSON-compatible data.
    shipment_data = [
        ShipmentResponse.model_validate(shipment).model_dump(mode="json")
        for shipment in shipments
    ]

    # Step 4: Store the result in Redis.
    set_cache(
        cache_key,
        shipment_data,
    )

    # Step 5: Return consistent Pydantic response objects.
    return [ShipmentResponse.model_validate(item) for item in shipment_data]


def get_shipment(
    db: Session,
    shipment_id: int,
    company_id: int,
):
    cache_key = _shipment_cache_key(
        company_id,
        shipment_id,
    )

    # Step 1: Check Redis.
    cached_shipment = get_cache(cache_key)

    if cached_shipment is not None:
        return ShipmentResponse.model_validate(cached_shipment)

    # Step 2: Cache miss — fetch from PostgreSQL.
    shipment = shipment_repository.get_shipment_by_id(
        db,
        shipment_id,
        company_id,
    )

    if shipment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Shipment not found",
        )

    # Step 3: Convert the database model to a Pydantic schema.
    shipment_response = ShipmentResponse.model_validate(shipment)

    # Step 4: Store JSON-compatible data in Redis.
    set_cache(
        cache_key,
        shipment_response.model_dump(mode="json"),
    )

    # Step 5: Return the same type on cache hit and miss.
    return shipment_response


def update_shipment(
    db: Session,
    shipment_id: int,
    company_id: int,
    shipment_data: ShipmentUpdate,
):
    """
    Update an existing shipment belonging to a company.
    """

    shipment = shipment_repository.get_shipment_by_id(
        db=db,
        shipment_id=shipment_id,
        company_id=company_id,
    )

    if shipment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Shipment not found",
        )

    update_data = shipment_data.model_dump(
        exclude_unset=True,
    )

    if not update_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No update fields provided",
        )

    required_fields = {
        "tracking_number",
        "origin",
        "destination",
        "status",
    }

    for field in required_fields:
        if update_data.get(field, "not_provided") is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=f"{field} cannot be null",
            )

    try:
        shipment = shipment_repository.update_shipment(
            db=db,
            shipment=shipment,
            update_data=update_data,
        )

        db.commit()
        db.refresh(shipment)

        delete_cache(
            _shipment_cache_key(
                company_id,
                shipment_id,
            )
        )

        delete_cache_pattern(f"flowpilot:shipments:{company_id}:*")

        return shipment

    except IntegrityError as exc:
        db.rollback()
        _handle_integrity_error(exc)


def delete_shipment(
    db: Session,
    shipment_id: int,
    company_id: int,
):
    """
    Delete a shipment belonging to a specific company.
    """

    shipment = shipment_repository.get_shipment_by_id(
        db=db,
        shipment_id=shipment_id,
        company_id=company_id,
    )

    if shipment is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Shipment not found",
        )

    shipment_repository.delete_shipment(
        db=db,
        shipment=shipment,
    )

    db.commit()

    delete_cache(
        _shipment_cache_key(
            company_id,
            shipment_id,
        )
    )

    delete_cache_pattern(f"flowpilot:shipments:{company_id}:*")


def update_shipment_from_easypost(
    db: Session,
    tracker_data: EasyPostTrackerEventData,
):
    """
    Update a FlowPilot shipment using EasyPost tracker information.
    """

    # 1. Find the shipment using its EasyPost tracker ID.
    shipment = shipment_repository.get_shipment_by_easypost_tracker_id(
        db=db,
        easypost_tracker_id=tracker_data.id,
    )

    # 2. No linked shipment exists.
    if shipment is None:
        return None

    # 3. Prepare the fields received from EasyPost.
    update_data: dict[str, Any] = {
        "provider_status": tracker_data.status,
        "provider_status_detail": tracker_data.status_detail,
        "carrier": tracker_data.carrier,
        "tracking_url": tracker_data.public_url,
        "tracking_details": tracker_data.tracking_details,
    }

    # 4. Convert the estimated delivery date into a datetime.
    if tracker_data.est_delivery_date is not None:
        update_data["provider_estimated_delivery"] = datetime.fromisoformat(
            tracker_data.est_delivery_date
        )

    # 5. Update the database.
    try:
        shipment_repository.update_shipment(
            db=db,
            shipment=shipment,
            update_data=update_data,
        )

        db.commit()
        db.refresh(shipment)

    except Exception:
        db.rollback()
        raise

    # 6. Invalidate Redis caches after a successful commit.
    delete_cache(
        _shipment_cache_key(
            shipment.company_id,
            shipment.id,
        )
    )

    delete_cache_pattern(f"flowpilot:shipments:{shipment.company_id}:*")

    return shipment
