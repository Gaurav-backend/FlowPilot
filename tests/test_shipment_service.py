from datetime import datetime
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.models.company import Company
from app.models.shipment import Shipment
from app.schemas.shipment import ShipmentCreate, ShipmentUpdate
from app.schemas.webhook import EasyPostTrackerEventData
from app.services import shipment_service


def create_test_company(db_session):
    company = Company(
        name="Service Test Company",
        slug="service-test-company",
    )
    db_session.add(company)
    db_session.flush()
    return company


def create_test_shipment(db_session, company_id):
    shipment = Shipment(
        company_id=company_id,
        tracking_number="SERVICE-001",
        origin="Delhi",
        destination="Mumbai",
        status="pending",
    )
    db_session.add(shipment)
    db_session.commit()
    db_session.refresh(shipment)
    return shipment


def test_create_shipment_fails_when_company_does_not_exist(db_session):
    with pytest.raises(HTTPException) as exc_info:
        shipment_service.create_shipment(
            db=db_session,
            company_id=999999,
            shipment_data=ShipmentCreate(
                tracking_number="MISSING-001",
                origin="Delhi",
                destination="Mumbai",
            ),
        )

    assert exc_info.value.status_code == 404
    assert exc_info.value.detail == "Company not found"


def test_get_company_shipments_fails_when_company_does_not_exist(
    db_session,
):
    with pytest.raises(HTTPException) as exc_info:
        shipment_service.get_company_shipments(
            db=db_session,
            company_id=999999,
        )

    assert exc_info.value.status_code == 404


def test_get_shipment_returns_404_when_shipment_does_not_exist(
    db_session,
    monkeypatch,
):
    monkeypatch.setattr(
        shipment_service,
        "get_cache",
        lambda key: None,
    )

    with pytest.raises(HTTPException) as exc_info:
        shipment_service.get_shipment(
            db=db_session,
            shipment_id=999999,
            company_id=999999,
        )

    assert exc_info.value.status_code == 404
    assert exc_info.value.detail == "Shipment not found"


def test_update_shipment_returns_404_when_shipment_does_not_exist(
    db_session,
):
    with pytest.raises(HTTPException) as exc_info:
        shipment_service.update_shipment(
            db=db_session,
            shipment_id=999999,
            company_id=999999,
            shipment_data=ShipmentUpdate(status="in_transit"),
        )

    assert exc_info.value.status_code == 404


def test_update_shipment_rejects_empty_update(db_session):
    company = create_test_company(db_session)
    shipment = create_test_shipment(db_session, company.id)

    with pytest.raises(HTTPException) as exc_info:
        shipment_service.update_shipment(
            db=db_session,
            shipment_id=shipment.id,
            company_id=company.id,
            shipment_data=ShipmentUpdate(),
        )

    assert exc_info.value.status_code == 400
    assert exc_info.value.detail == "No update fields provided"


def test_update_shipment_rejects_null_required_field(db_session):
    company = create_test_company(db_session)
    shipment = create_test_shipment(db_session, company.id)

    with pytest.raises(HTTPException) as exc_info:
        shipment_service.update_shipment(
            db=db_session,
            shipment_id=shipment.id,
            company_id=company.id,
            shipment_data=ShipmentUpdate(origin=None),
        )

    assert exc_info.value.status_code == 422
    assert exc_info.value.detail == "origin cannot be null"


def test_get_shipment_uses_cached_data(db_session, monkeypatch):
    company = create_test_company(db_session)
    shipment = create_test_shipment(db_session, company.id)

    cached_data = shipment_service.ShipmentResponse.model_validate(shipment).model_dump(
        mode="json"
    )

    monkeypatch.setattr(
        shipment_service,
        "get_cache",
        lambda key: cached_data,
    )

    result = shipment_service.get_shipment(
        db=db_session,
        shipment_id=shipment.id,
        company_id=company.id,
    )

    assert result.id == shipment.id
    assert result.tracking_number == "SERVICE-001"


def test_get_company_shipments_uses_cached_data(db_session, monkeypatch):
    company = create_test_company(db_session)
    shipment = create_test_shipment(db_session, company.id)

    cached_data = [
        shipment_service.ShipmentResponse.model_validate(shipment).model_dump(
            mode="json"
        )
    ]

    monkeypatch.setattr(
        shipment_service,
        "get_cache",
        lambda key: cached_data,
    )

    result = shipment_service.get_company_shipments(
        db=db_session,
        company_id=company.id,
    )

    assert len(result) == 1
    assert result[0].tracking_number == "SERVICE-001"


def test_get_company_shipments_caches_database_results(
    db_session,
    monkeypatch,
):
    company = create_test_company(db_session)
    shipment = create_test_shipment(db_session, company.id)

    cache_calls = []

    monkeypatch.setattr(
        shipment_service,
        "get_cache",
        lambda key: None,
    )

    monkeypatch.setattr(
        shipment_service,
        "set_cache",
        lambda key, value: cache_calls.append((key, value)) or True,
    )

    result = shipment_service.get_company_shipments(
        db=db_session,
        company_id=company.id,
    )

    assert len(result) == 1
    assert result[0].id == shipment.id
    assert len(cache_calls) == 1
    assert cache_calls[0][1][0]["tracking_number"] == "SERVICE-001"


def test_update_shipment_from_easypost_returns_none_when_not_linked(
    db_session,
    monkeypatch,
):
    monkeypatch.setattr(
        shipment_service.shipment_repository,
        "get_shipment_by_easypost_tracker_id",
        lambda **kwargs: None,
    )

    tracker_data = EasyPostTrackerEventData(
        id="trk_missing",
        tracking_code="TRACK-MISSING",
        status="in_transit",
    )

    result = shipment_service.update_shipment_from_easypost(
        db=db_session,
        tracker_data=tracker_data,
    )

    assert result is None


def test_handle_integrity_error_returns_conflict():
    original_error = SimpleNamespace(
        diag=SimpleNamespace(
            constraint_name="uq_shipments_company_tracking",
        )
    )

    error = IntegrityError(
        "INSERT INTO shipments",
        {},
        original_error,
    )

    with pytest.raises(HTTPException) as exc_info:
        shipment_service._handle_integrity_error(error)

    assert exc_info.value.status_code == 409


def test_handle_integrity_error_reraises_unrelated_error():
    original_error = SimpleNamespace(
        diag=SimpleNamespace(
            constraint_name="some_other_constraint",
        )
    )

    error = IntegrityError(
        "INSERT INTO shipments",
        {},
        original_error,
    )

    with pytest.raises(IntegrityError) as exc_info:
        shipment_service._handle_integrity_error(error)

    assert exc_info.value is error


def test_update_shipment_from_easypost_updates_estimated_delivery(
    db_session,
    monkeypatch,
):
    company = create_test_company(db_session)
    shipment = create_test_shipment(db_session, company.id)

    shipment.easypost_tracker_id = "trk_service_test"
    db_session.commit()

    monkeypatch.setattr(
        shipment_service,
        "delete_cache",
        lambda key: True,
    )

    monkeypatch.setattr(
        shipment_service,
        "delete_cache_pattern",
        lambda pattern: 0,
    )

    tracker_data = EasyPostTrackerEventData(
        id="trk_service_test",
        tracking_code="SERVICE-001",
        status="in_transit",
        est_delivery_date="2026-11-15T12:00:00+00:00",
    )

    result = shipment_service.update_shipment_from_easypost(
        db=db_session,
        tracker_data=tracker_data,
    )

    assert result is not None
    assert result.provider_status == "in_transit"

    assert result.provider_estimated_delivery == datetime.fromisoformat(
        "2026-11-15T12:00:00+00:00"
    )


def make_duplicate_tracking_error():
    original_error = SimpleNamespace(
        diag=SimpleNamespace(constraint_name="uq_shipments_company_tracking")
    )
    return IntegrityError(
        "INSERT INTO shipments",
        {},
        original_error,
    )


def test_create_shipment_integrity_error_rolls_back(db_session, monkeypatch):
    company = create_test_company(db_session)
    error = make_duplicate_tracking_error()

    def fail_create(*args, **kwargs):
        raise error

    rollback = Mock(wraps=db_session.rollback)

    monkeypatch.setattr(
        shipment_service.shipment_repository,
        "create_shipment",
        fail_create,
    )
    monkeypatch.setattr(db_session, "rollback", rollback)

    with pytest.raises(HTTPException) as exc_info:
        shipment_service.create_shipment(
            db=db_session,
            company_id=company.id,
            shipment_data=ShipmentCreate(
                tracking_number="DUPLICATE-001",
                origin="Delhi",
                destination="Mumbai",
            ),
        )

    assert exc_info.value.status_code == 409
    rollback.assert_called_once()


def test_update_shipment_integrity_error_rolls_back(db_session, monkeypatch):
    company = create_test_company(db_session)
    shipment = create_test_shipment(db_session, company.id)
    error = make_duplicate_tracking_error()

    def fail_update(*args, **kwargs):
        raise error

    rollback = Mock(wraps=db_session.rollback)

    monkeypatch.setattr(
        shipment_service.shipment_repository,
        "update_shipment",
        fail_update,
    )
    monkeypatch.setattr(db_session, "rollback", rollback)

    with pytest.raises(HTTPException) as exc_info:
        shipment_service.update_shipment(
            db=db_session,
            shipment_id=shipment.id,
            company_id=company.id,
            shipment_data=ShipmentUpdate(tracking_number="DUPLICATE-001"),
        )

    assert exc_info.value.status_code == 409
    rollback.assert_called_once()


def test_delete_shipment_returns_404_when_missing(db_session, monkeypatch):
    monkeypatch.setattr(
        shipment_service.shipment_repository,
        "get_shipment_by_id",
        lambda *args, **kwargs: None,
    )

    with pytest.raises(HTTPException) as exc_info:
        shipment_service.delete_shipment(
            db=db_session,
            shipment_id=999999,
            company_id=999999,
        )

    assert exc_info.value.status_code == 404
    assert exc_info.value.detail == "Shipment not found"


def test_easypost_update_without_estimated_delivery(db_session, monkeypatch):
    company = create_test_company(db_session)
    shipment = create_test_shipment(db_session, company.id)

    shipment.easypost_tracker_id = "trk_no_date"
    db_session.commit()

    monkeypatch.setattr(
        shipment_service,
        "delete_cache",
        lambda key: True,
    )
    monkeypatch.setattr(
        shipment_service,
        "delete_cache_pattern",
        lambda pattern: 0,
    )

    tracker_data = EasyPostTrackerEventData(
        id="trk_no_date",
        tracking_code="SERVICE-001",
        status="in_transit",
        est_delivery_date=None,
    )

    result = shipment_service.update_shipment_from_easypost(
        db=db_session,
        tracker_data=tracker_data,
    )

    assert result is not None
    assert result.provider_status == "in_transit"
    assert result.provider_estimated_delivery is None


def test_easypost_update_failure_rolls_back(db_session, monkeypatch):
    company = create_test_company(db_session)
    shipment = create_test_shipment(db_session, company.id)

    shipment.easypost_tracker_id = "trk_failure"
    db_session.commit()

    def fail_update(*args, **kwargs):
        raise RuntimeError("Simulated database failure")

    rollback = Mock(wraps=db_session.rollback)

    monkeypatch.setattr(
        shipment_service.shipment_repository,
        "update_shipment",
        fail_update,
    )
    monkeypatch.setattr(db_session, "rollback", rollback)

    tracker_data = EasyPostTrackerEventData(
        id="trk_failure",
        tracking_code="SERVICE-001",
        status="in_transit",
    )

    with pytest.raises(
        RuntimeError,
        match="Simulated database failure",
    ):
        shipment_service.update_shipment_from_easypost(
            db=db_session,
            tracker_data=tracker_data,
        )

    rollback.assert_called_once()
