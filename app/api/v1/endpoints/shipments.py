from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Response,
    status,
)
from sqlalchemy.orm import Session

from app.api.deps import require_company_admin
from app.db.session import get_db
from app.models.user import User
from app.schemas.shipment import (
    ShipmentCreate,
    ShipmentResponse,
    ShipmentStatus,
    ShipmentUpdate,
)
from app.services import shipment_service

router = APIRouter(
    tags=["Shipments"],
)


def verify_company_access(
    company_id: int,
    current_user: User,
):
    if current_user.company_id != company_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You cannot access another company's data",
        )


@router.post(
    "/companies/{company_id}/shipments",
    response_model=ShipmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_shipment(
    company_id: int,
    shipment_data: ShipmentCreate,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[
        User,
        Depends(require_company_admin),
    ],
):
    verify_company_access(company_id, current_user)

    return shipment_service.create_shipment(
        db=db,
        company_id=company_id,
        shipment_data=shipment_data,
    )


@router.get(
    "/companies/{company_id}/shipments",
    response_model=list[ShipmentResponse],
)
def get_company_shipments(
    company_id: int,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[User, Depends(require_company_admin)],
    shipment_status: Annotated[
        ShipmentStatus | None,
        Query(alias="status"),
    ] = None,
    skip: Annotated[int, Query(ge=0)] = 0,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    sort_by: Annotated[
        str,
        Query(pattern="^(created_at|tracking_number|status|estimated_delivery)$"),
    ] = "created_at",
    sort_order: Annotated[
        str,
        Query(pattern="^(asc|desc)$"),
    ] = "desc",
):
    verify_company_access(company_id, current_user)

    return shipment_service.get_company_shipments(
        db=db,
        company_id=company_id,
        shipment_status=shipment_status,
        skip=skip,
        limit=limit,
        sort_by=sort_by,
        sort_order=sort_order,
    )


@router.get(
    "/companies/{company_id}/shipments/{shipment_id}",
    response_model=ShipmentResponse,
)
def get_shipment(
    company_id: int,
    shipment_id: int,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[
        User,
        Depends(require_company_admin),
    ],
):
    verify_company_access(company_id, current_user)

    return shipment_service.get_shipment(
        db=db,
        shipment_id=shipment_id,
        company_id=company_id,
    )


@router.patch(
    "/companies/{company_id}/shipments/{shipment_id}",
    response_model=ShipmentResponse,
)
def update_shipment(
    company_id: int,
    shipment_id: int,
    shipment_data: ShipmentUpdate,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[
        User,
        Depends(require_company_admin),
    ],
):
    verify_company_access(company_id, current_user)

    return shipment_service.update_shipment(
        db=db,
        shipment_id=shipment_id,
        company_id=company_id,
        shipment_data=shipment_data,
    )


@router.delete(
    "/companies/{company_id}/shipments/{shipment_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_shipment(
    company_id: int,
    shipment_id: int,
    db: Annotated[Session, Depends(get_db)],
    current_user: Annotated[
        User,
        Depends(require_company_admin),
    ],
):
    verify_company_access(company_id, current_user)

    shipment_service.delete_shipment(
        db=db,
        shipment_id=shipment_id,
        company_id=company_id,
    )

    return Response(status_code=status.HTTP_204_NO_CONTENT)
