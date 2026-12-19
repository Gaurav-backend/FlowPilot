from fastapi.testclient import TestClient

from app.models.company import Company
from app.models.shipment import Shipment
from app.schemas.shipment import ShipmentUpdate
from app.services import shipment_service


def create_shipment(client: TestClient, company_id: int, headers: dict):
    """Helper function to create a shipment."""

    return client.post(
        f"/api/v1/companies/{company_id}/shipments",
        json={
            "tracking_number": "FLOW1001",
            "origin": "Delhi",
            "destination": "Mumbai",
        },
        headers=headers,
    )


def test_create_shipment_successfully(
    client: TestClient,
    admin_headers: dict,
    admin_company_id: int,
):
    response = create_shipment(
        client,
        admin_company_id,
        admin_headers,
    )

    assert response.status_code == 201

    data = response.json()

    assert data["id"] is not None
    assert data["company_id"] == admin_company_id
    assert data["tracking_number"] == "FLOW1001"
    assert data["origin"] == "Delhi"
    assert data["destination"] == "Mumbai"
    assert data["status"] == "pending"
    assert "created_at" in data


def test_get_company_shipments(
    client: TestClient,
    admin_headers: dict,
    admin_company_id: int,
):
    create_shipment(
        client,
        admin_company_id,
        admin_headers,
    )

    response = client.get(
        f"/api/v1/companies/{admin_company_id}/shipments",
        headers=admin_headers,
    )

    assert response.status_code == 200

    shipments = response.json()

    assert len(shipments) == 1
    assert shipments[0]["tracking_number"] == "FLOW1001"


def test_get_shipment_successfully(
    client: TestClient,
    admin_headers: dict,
    admin_company_id: int,
):
    create_response = create_shipment(
        client,
        admin_company_id,
        admin_headers,
    )

    shipment_id = create_response.json()["id"]

    response = client.get(
        f"/api/v1/companies/{admin_company_id}/shipments/{shipment_id}",
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == shipment_id


def test_update_shipment_successfully(
    client: TestClient,
    admin_headers: dict,
    admin_company_id: int,
):
    create_response = create_shipment(
        client,
        admin_company_id,
        admin_headers,
    )

    shipment_id = create_response.json()["id"]

    response = client.patch(
        f"/api/v1/companies/{admin_company_id}/shipments/{shipment_id}",
        json={
            "status": "in_transit",
            "origin": "Delhi Airport",
        },
        headers=admin_headers,
    )

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == shipment_id
    assert data["status"] == "in_transit"
    assert data["origin"] == "Delhi Airport"


def test_delete_shipment_successfully(
    client: TestClient,
    admin_headers: dict,
    admin_company_id: int,
):
    create_response = create_shipment(
        client,
        admin_company_id,
        admin_headers,
    )

    shipment_id = create_response.json()["id"]

    response = client.delete(
        f"/api/v1/companies/{admin_company_id}/shipments/{shipment_id}",
        headers=admin_headers,
    )

    assert response.status_code == 204
    assert response.content == b""

    # Verify that the shipment was deleted.
    get_response = client.get(
        f"/api/v1/companies/{admin_company_id}/shipments/{shipment_id}",
        headers=admin_headers,
    )

    assert get_response.status_code == 404


def test_get_nonexistent_shipment(
    client: TestClient,
    admin_headers: dict,
    admin_company_id: int,
):
    response = client.get(
        f"/api/v1/companies/{admin_company_id}/shipments/999999",
        headers=admin_headers,
    )

    assert response.status_code == 404


def test_create_shipment_with_invalid_data(
    client: TestClient,
    admin_headers: dict,
    admin_company_id: int,
):
    response = client.post(
        f"/api/v1/companies/{admin_company_id}/shipments",
        json={
            "tracking_number": "",
            "origin": "Delhi",
            "destination": "Mumbai",
        },
        headers=admin_headers,
    )

    assert response.status_code == 422


def test_create_shipment_without_authentication(
    client: TestClient,
    admin_company_id: int,
):
    response = client.post(
        f"/api/v1/companies/{admin_company_id}/shipments",
        json={
            "tracking_number": "FLOW1002",
            "origin": "Delhi",
            "destination": "Mumbai",
        },
    )

    assert response.status_code == 401


def test_admin_cannot_access_another_company_shipments(
    client: TestClient,
    admin_headers: dict,
):
    # Create another company.
    company_response = client.post(
        "/api/v1/companies/",
        json={
            "name": "Another Logistics Company",
            "slug": "another-logistics-company",
        },
    )

    assert company_response.status_code == 201

    another_company_id = company_response.json()["id"]

    # Administrator belongs to a different company.
    response = client.get(
        f"/api/v1/companies/{another_company_id}/shipments",
        headers=admin_headers,
    )

    assert response.status_code == 403


def test_shipment_pagination(
    client,
    admin_headers,
    admin_company_id,
):
    company_id = admin_company_id

    # Create 5 shipments.
    for number in range(5):
        response = client.post(
            f"/api/v1/companies/{company_id}/shipments",
            json={
                "tracking_number": f"TRACK-{number}",
                "origin": "Delhi",
                "destination": "Mumbai",
            },
            headers=admin_headers,
        )
        assert response.status_code == 201

    # First page.
    first_page = client.get(
        f"/api/v1/companies/{company_id}/shipments",
        params={"skip": 0, "limit": 2},
        headers=admin_headers,
    )

    # Second page.
    second_page = client.get(
        f"/api/v1/companies/{company_id}/shipments",
        params={"skip": 2, "limit": 2},
        headers=admin_headers,
    )

    assert first_page.status_code == 200
    assert second_page.status_code == 200

    assert len(first_page.json()) == 2
    assert len(second_page.json()) == 2

    first_ids = {shipment["id"] for shipment in first_page.json()}
    second_ids = {shipment["id"] for shipment in second_page.json()}

    assert first_ids.isdisjoint(second_ids)


def test_filter_shipments_by_status(
    client,
    admin_headers,
    admin_company_id,
):
    company_id = admin_company_id

    statuses = [
        "pending",
        "delivered",
        "pending",
        "failed",
    ]

    for number, shipment_status in enumerate(statuses):
        response = client.post(
            f"/api/v1/companies/{company_id}/shipments",
            json={
                "tracking_number": f"FILTER-{number}",
                "origin": "Delhi",
                "destination": "Mumbai",
            },
            headers=admin_headers,
        )

        assert response.status_code == 201

        if shipment_status != "pending":
            update_response = client.patch(
                f"/api/v1/companies/{company_id}/shipments/{response.json()['id']}",
                json={"status": shipment_status},
                headers=admin_headers,
            )

            assert update_response.status_code == 200

    response = client.get(
        f"/api/v1/companies/{company_id}/shipments",
        params={"status": "pending"},
        headers=admin_headers,
    )

    assert response.status_code == 200

    shipments = response.json()

    assert len(shipments) == 2

    assert all(shipment["status"] == "pending" for shipment in shipments)


def test_invalid_shipment_status_filter(
    client,
    admin_headers,
    admin_company_id,
):
    response = client.get(
        f"/api/v1/companies/{admin_company_id}/shipments",
        params={"status": "unknown"},
        headers=admin_headers,
    )

    assert response.status_code == 422


def create_sorting_shipment(
    client: TestClient,
    company_id: int,
    headers: dict,
    tracking_number: str,
    shipment_status: str = "pending",
):
    """Create a shipment for sorting tests."""

    response = client.post(
        f"/api/v1/companies/{company_id}/shipments",
        json={
            "tracking_number": tracking_number,
            "origin": "Delhi",
            "destination": "Mumbai",
        },
        headers=headers,
    )

    assert response.status_code == 201

    shipment = response.json()

    if shipment_status != "pending":
        update_response = client.patch(
            f"/api/v1/companies/{company_id}/shipments/{shipment['id']}",
            json={"status": shipment_status},
            headers=headers,
        )

        assert update_response.status_code == 200
        shipment = update_response.json()

    return shipment


def test_sort_shipments_by_tracking_number_ascending(
    client,
    admin_headers,
    admin_company_id,
):
    company_id = admin_company_id

    for tracking_number in [
        "SORT-C",
        "SORT-A",
        "SORT-B",
    ]:
        create_sorting_shipment(
            client,
            company_id,
            admin_headers,
            tracking_number,
        )

    response = client.get(
        f"/api/v1/companies/{company_id}/shipments",
        params={
            "sort_by": "tracking_number",
            "sort_order": "asc",
        },
        headers=admin_headers,
    )

    assert response.status_code == 200

    shipments = response.json()

    tracking_numbers = [shipment["tracking_number"] for shipment in shipments]

    assert tracking_numbers == [
        "SORT-A",
        "SORT-B",
        "SORT-C",
    ]


def test_sort_shipments_by_tracking_number_descending(
    client,
    admin_headers,
    admin_company_id,
):
    company_id = admin_company_id

    for tracking_number in [
        "SORT-A",
        "SORT-C",
        "SORT-B",
    ]:
        create_sorting_shipment(
            client,
            company_id,
            admin_headers,
            tracking_number,
        )

    response = client.get(
        f"/api/v1/companies/{company_id}/shipments",
        params={
            "sort_by": "tracking_number",
            "sort_order": "desc",
        },
        headers=admin_headers,
    )

    assert response.status_code == 200

    tracking_numbers = [shipment["tracking_number"] for shipment in response.json()]

    assert tracking_numbers == [
        "SORT-C",
        "SORT-B",
        "SORT-A",
    ]


def test_sort_shipments_by_created_at_ascending(
    client,
    admin_headers,
    admin_company_id,
):
    company_id = admin_company_id

    for number in range(3):
        create_sorting_shipment(
            client,
            company_id,
            admin_headers,
            f"DATE-{number}",
        )

    response = client.get(
        f"/api/v1/companies/{company_id}/shipments",
        params={
            "sort_by": "created_at",
            "sort_order": "asc",
        },
        headers=admin_headers,
    )

    assert response.status_code == 200

    shipments = response.json()

    actual_order = [(shipment["created_at"], shipment["id"]) for shipment in shipments]

    assert actual_order == sorted(actual_order)


def test_sort_shipments_by_created_at_descending(
    client,
    admin_headers,
    admin_company_id,
):
    company_id = admin_company_id

    for number in range(3):
        create_sorting_shipment(
            client,
            company_id,
            admin_headers,
            f"DATE-DESC-{number}",
        )

    response = client.get(
        f"/api/v1/companies/{company_id}/shipments",
        params={
            "sort_by": "created_at",
            "sort_order": "desc",
        },
        headers=admin_headers,
    )

    assert response.status_code == 200

    shipments = response.json()

    actual_order = [(shipment["created_at"], shipment["id"]) for shipment in shipments]

    assert actual_order == sorted(
        actual_order,
        reverse=True,
    )


def test_sort_shipments_by_status_ascending(
    client,
    admin_headers,
    admin_company_id,
):
    company_id = admin_company_id

    test_shipments = [
        ("STATUS-1", "pending"),
        ("STATUS-2", "failed"),
        ("STATUS-3", "delivered"),
    ]

    for tracking_number, shipment_status in test_shipments:
        create_sorting_shipment(
            client,
            company_id,
            admin_headers,
            tracking_number,
            shipment_status,
        )

    response = client.get(
        f"/api/v1/companies/{company_id}/shipments",
        params={
            "sort_by": "status",
            "sort_order": "asc",
        },
        headers=admin_headers,
    )

    assert response.status_code == 200

    statuses = [shipment["status"] for shipment in response.json()]

    assert statuses == [
        "delivered",
        "failed",
        "pending",
    ]


def test_invalid_sort_by(
    client,
    admin_headers,
    admin_company_id,
):
    response = client.get(
        f"/api/v1/companies/{admin_company_id}/shipments",
        params={"sort_by": "password"},
        headers=admin_headers,
    )

    assert response.status_code == 422


def test_invalid_sort_order(
    client,
    admin_headers,
    admin_company_id,
):
    response = client.get(
        f"/api/v1/companies/{admin_company_id}/shipments",
        params={"sort_order": "sideways"},
        headers=admin_headers,
    )

    assert response.status_code == 422


def test_sorting_with_pagination(
    client,
    admin_headers,
    admin_company_id,
):
    company_id = admin_company_id

    for tracking_number in [
        "PAGE-E",
        "PAGE-C",
        "PAGE-A",
        "PAGE-D",
        "PAGE-B",
    ]:
        create_sorting_shipment(
            client,
            company_id,
            admin_headers,
            tracking_number,
        )

    first_page = client.get(
        f"/api/v1/companies/{company_id}/shipments",
        params={
            "sort_by": "tracking_number",
            "sort_order": "asc",
            "skip": 0,
            "limit": 2,
        },
        headers=admin_headers,
    )

    second_page = client.get(
        f"/api/v1/companies/{company_id}/shipments",
        params={
            "sort_by": "tracking_number",
            "sort_order": "asc",
            "skip": 2,
            "limit": 2,
        },
        headers=admin_headers,
    )

    assert first_page.status_code == 200
    assert second_page.status_code == 200

    first_tracking = [item["tracking_number"] for item in first_page.json()]

    second_tracking = [item["tracking_number"] for item in second_page.json()]

    assert first_tracking == [
        "PAGE-A",
        "PAGE-B",
    ]

    assert second_tracking == [
        "PAGE-C",
        "PAGE-D",
    ]


def test_sorting_with_status_filter(
    client,
    admin_headers,
    admin_company_id,
):
    company_id = admin_company_id

    test_shipments = [
        ("FILTER-C", "delivered"),
        ("FILTER-A", "pending"),
        ("FILTER-B", "delivered"),
    ]

    for tracking_number, shipment_status in test_shipments:
        create_sorting_shipment(
            client,
            company_id,
            admin_headers,
            tracking_number,
            shipment_status,
        )

    response = client.get(
        f"/api/v1/companies/{company_id}/shipments",
        params={
            "status": "delivered",
            "sort_by": "tracking_number",
            "sort_order": "asc",
        },
        headers=admin_headers,
    )

    assert response.status_code == 200

    shipments = response.json()

    assert [item["tracking_number"] for item in shipments] == [
        "FILTER-B",
        "FILTER-C",
    ]

    assert all(item["status"] == "delivered" for item in shipments)


def test_update_shipment_service_succeeds_when_cache_invalidation_fails(
    db_session,
    monkeypatch,
):
    # Arrange: Create a company.
    company = Company(
        name="Cache Test Company",
        slug="cache-test-company",
    )

    db_session.add(company)
    db_session.flush()

    # Create a shipment directly in the test database.
    shipment = Shipment(
        company_id=company.id,
        tracking_number="CACHE-UPDATE-001",
        origin="Delhi",
        destination="Mumbai",
        status="pending",
    )

    db_session.add(shipment)
    db_session.commit()

    shipment_id = shipment.id
    company_id = company.id

    # Simulate failed cache deletion.
    monkeypatch.setattr(
        shipment_service,
        "delete_cache",
        lambda key: False,
    )

    monkeypatch.setattr(
        shipment_service,
        "delete_cache_pattern",
        lambda pattern: 0,
    )

    # Act: Update the shipment.
    updated_shipment = shipment_service.update_shipment(
        db=db_session,
        shipment_id=shipment_id,
        company_id=company_id,
        shipment_data=ShipmentUpdate(
            status="in_transit",
        ),
    )

    # Assert: The database update succeeded.
    assert updated_shipment.id == shipment_id
    assert updated_shipment.status == "in_transit"


def test_delete_shipment_service_succeeds_when_cache_invalidation_fails(
    db_session,
    monkeypatch,
):
    # Arrange: Create a company.
    company = Company(
        name="Cache Delete Test Company",
        slug="cache-delete-test-company",
    )

    db_session.add(company)
    db_session.flush()

    # Create a shipment.
    shipment = Shipment(
        company_id=company.id,
        tracking_number="CACHE-DELETE-001",
        origin="Delhi",
        destination="Mumbai",
        status="pending",
    )

    db_session.add(shipment)
    db_session.commit()

    shipment_id = shipment.id
    company_id = company.id

    # Simulate failed cache deletion.
    monkeypatch.setattr(
        shipment_service,
        "delete_cache",
        lambda key: False,
    )

    monkeypatch.setattr(
        shipment_service,
        "delete_cache_pattern",
        lambda pattern: 0,
    )

    # Act: Delete the shipment.
    result = shipment_service.delete_shipment(
        db=db_session,
        shipment_id=shipment_id,
        company_id=company_id,
    )

    # Assert: The service completed successfully.
    assert result is None

    # Verify directly through the repository.
    from app.repositories import shipment_repository

    deleted_shipment = shipment_repository.get_shipment_by_id(
        db=db_session,
        shipment_id=shipment_id,
        company_id=company_id,
    )

    assert deleted_shipment is None


def test_update_shipment_succeeds_when_cache_invalidation_fails(
    client,
    admin_headers,
    admin_company_id,
    monkeypatch,
):
    # Simulate failed Redis cache invalidation.
    invalidation_calls = []

    def failed_delete_cache(key):
        invalidation_calls.append(("single", key))
        return False

    def failed_delete_cache_pattern(pattern):
        invalidation_calls.append(("pattern", pattern))
        return 0

    monkeypatch.setattr(
        shipment_service,
        "delete_cache",
        failed_delete_cache,
    )

    monkeypatch.setattr(
        shipment_service,
        "delete_cache_pattern",
        failed_delete_cache_pattern,
    )

    # Create a shipment.
    create_response = create_shipment(
        client,
        admin_company_id,
        admin_headers,
    )

    assert create_response.status_code == 201

    shipment_id = create_response.json()["id"]

    # Update the shipment.
    response = client.patch(
        f"/api/v1/companies/{admin_company_id}/shipments/{shipment_id}",
        json={"status": "in_transit"},
        headers=admin_headers,
    )

    # Database update should succeed despite cache failure.
    assert response.status_code == 200
    assert response.json()["status"] == "in_transit"

    # Both cache invalidation operations were attempted.
    assert len(invalidation_calls) == 3

    assert invalidation_calls[-2][0] == "single"
    assert invalidation_calls[-1][0] == "pattern"


def test_delete_shipment_succeeds_when_cache_invalidation_fails(
    client,
    admin_headers,
    admin_company_id,
    monkeypatch,
):
    invalidation_calls = []

    def failed_delete_cache(key):
        invalidation_calls.append(("single", key))
        return False

    def failed_delete_cache_pattern(pattern):
        invalidation_calls.append(("pattern", pattern))
        return 0

    monkeypatch.setattr(
        shipment_service,
        "delete_cache",
        failed_delete_cache,
    )

    monkeypatch.setattr(
        shipment_service,
        "delete_cache_pattern",
        failed_delete_cache_pattern,
    )

    # Create a shipment.
    create_response = create_shipment(
        client,
        admin_company_id,
        admin_headers,
    )

    assert create_response.status_code == 201

    shipment_id = create_response.json()["id"]

    # Delete the shipment.
    response = client.delete(
        f"/api/v1/companies/{admin_company_id}/shipments/{shipment_id}",
        headers=admin_headers,
    )

    # Database deletion should succeed despite cache failure.
    assert response.status_code == 204
    assert response.content == b""

    # Both cache invalidation operations were attempted.
    assert len(invalidation_calls) == 3

    assert invalidation_calls[-2][0] == "single"
    assert invalidation_calls[-1][0] == "pattern"
