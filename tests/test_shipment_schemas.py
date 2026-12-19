import pytest
from pydantic import ValidationError

from app.schemas.shipment import (
    ShipmentCreate,
    ShipmentUpdate,
)


def test_valid_shipment_creation():

    shipment = ShipmentCreate(
        tracking_number="FP10001",
        origin="Delhi",
        destination="Mumbai",
    )

    assert shipment.tracking_number == "FP10001"
    assert shipment.origin == "Delhi"
    assert shipment.destination == "Mumbai"


def test_shipment_default_estimated_delivery():

    shipment = ShipmentCreate(
        tracking_number="FP10002",
        origin="Delhi",
        destination="Mumbai",
    )

    assert shipment.estimated_delivery is None


def test_invalid_shipment_status():

    with pytest.raises(ValidationError):
        ShipmentUpdate(
            status="flying",
        )


def test_company_id_not_allowed_in_create():

    with pytest.raises(ValidationError):
        ShipmentCreate(
            tracking_number="FP10003",
            origin="Delhi",
            destination="Mumbai",
            company_id=999,
        )


def test_valid_shipment_update():

    shipment = ShipmentUpdate(
        status="in_transit",
        origin="Delhi Warehouse",
    )

    assert shipment.status == "in_transit"
    assert shipment.origin == "Delhi Warehouse"


def test_empty_tracking_number_rejected():

    with pytest.raises(ValidationError):
        ShipmentCreate(
            tracking_number="",
            origin="Delhi",
            destination="Mumbai",
        )
