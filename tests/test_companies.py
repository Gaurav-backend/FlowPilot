def test_create_company_successfully(client):

    response = client.post(
        "/api/v1/companies/",
        json={
            "name": "FastTrack Logistics",
            "slug": "fasttrack-logistics",
        },
    )

    assert response.status_code == 201

    data = response.json()

    assert data["name"] == "FastTrack Logistics"
    assert data["slug"] == "fasttrack-logistics"
    assert data["id"] is not None
    assert "created_at" in data


def test_get_company_successfully(client):

    create_response = client.post(
        "/api/v1/companies/",
        json={
            "name": "QuickShip",
            "slug": "quickship",
        },
    )

    company_id = create_response.json()["id"]

    response = client.get(f"/api/v1/companies/{company_id}")

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == company_id
    assert data["name"] == "QuickShip"
    assert data["slug"] == "quickship"


def test_create_duplicate_company_slug(client):

    payload = {
        "name": "FastTrack Logistics",
        "slug": "fasttrack",
    }

    first_response = client.post(
        "/api/v1/companies/",
        json=payload,
    )

    second_response = client.post(
        "/api/v1/companies/",
        json={
            "name": "FastTrack Express",
            "slug": "fasttrack",
        },
    )

    assert first_response.status_code == 201
    assert second_response.status_code == 409

    assert second_response.json()["detail"] == ("Company slug already exists")


def test_get_nonexistent_company(client):

    response = client.get("/api/v1/companies/999999")

    assert response.status_code == 404

    assert response.json()["detail"] == "Company not found"


def test_create_company_with_invalid_slug(client):

    response = client.post(
        "/api/v1/companies/",
        json={
            "name": "FastTrack Logistics",
            "slug": "FastTrack Logistics",
        },
    )

    assert response.status_code == 422


def test_create_company_with_invalid_name(client):

    response = client.post(
        "/api/v1/companies/",
        json={
            "name": "A",
            "slug": "valid-company",
        },
    )

    assert response.status_code == 422
