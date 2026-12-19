import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.security import (
    create_access_token,
    get_password_hash,
    verify_password,
)
from app.db.session import get_db
from app.main import app as fastapi_app
from app.models.company import Company
from app.models.user import User

# --------------------------------------------------
# FIXTURE: CREATE AN ADMIN AND GENERATE JWT
# --------------------------------------------------


@pytest.fixture
def admin_context(client: TestClient):
    override_get_db = fastapi_app.dependency_overrides[get_db]

    db_generator = override_get_db()
    db = next(db_generator)

    try:
        company = Company(
            name="Test Admin Company",
            slug="test-admin-company",
        )

        db.add(company)
        db.flush()

        company_id = company.id

        admin = User(
            company_id=company_id,
            email="admin-test@example.com",
            password_hash=get_password_hash("TestAdminPassword123"),
            role="admin",
            is_active=True,
        )

        db.add(admin)
        db.flush()

        admin_id = admin.id

        db.commit()

        token = create_access_token(data={"sub": str(admin_id)})

        return {
            "company_id": company_id,
            "headers": {"Authorization": f"Bearer {token}"},
        }

    finally:
        db_generator.close()


@pytest.fixture
def admin_headers(admin_context):
    return admin_context["headers"]


@pytest.fixture
def admin_company_id(admin_context):
    return admin_context["company_id"]


# --------------------------------------------------
# TEST 1: CREATE USER SUCCESSFULLY
# --------------------------------------------------


def test_create_user_successfully(
    client: TestClient,
    admin_headers: dict,
    admin_company_id: int,
):
    response = client.post(
        f"/api/v1/companies/{admin_company_id}/users",
        json={
            "email": "rahul@example.com",
            "password": "MyStrongPassword123",
        },
        headers=admin_headers,
    )

    assert response.status_code == 201

    data = response.json()

    assert data["email"] == "rahul@example.com"
    assert data["company_id"] == admin_company_id
    assert data["role"] == "staff"
    assert data["is_active"] is True

    assert "password" not in data
    assert "password_hash" not in data


# --------------------------------------------------
# TEST 2: DUPLICATE USER EMAIL
# --------------------------------------------------


def test_duplicate_user_email(
    client: TestClient,
    admin_headers: dict,
    admin_company_id: int,
):
    payload = {
        "email": "rahul@example.com",
        "password": "MyStrongPassword123",
    }

    url = f"/api/v1/companies/{admin_company_id}/users"

    first = client.post(
        url,
        json=payload,
        headers=admin_headers,
    )

    second = client.post(
        url,
        json=payload,
        headers=admin_headers,
    )

    assert first.status_code == 201
    assert second.status_code == 409


# --------------------------------------------------
# TEST 3: NONEXISTENT COMPANY / TENANT ACCESS
# --------------------------------------------------


def test_create_user_for_nonexistent_company(
    client: TestClient,
    admin_headers: dict,
):
    response = client.post(
        "/api/v1/companies/999999/users",
        json={
            "email": "rahul@example.com",
            "password": "MyStrongPassword123",
        },
        headers=admin_headers,
    )

    # The company does not belong to this administrator.
    assert response.status_code == 403


# --------------------------------------------------
# TEST 4: LIST COMPANY USERS
# --------------------------------------------------


def test_list_company_users(
    client: TestClient,
    admin_headers: dict,
    admin_company_id: int,
):
    client.post(
        f"/api/v1/companies/{admin_company_id}/users",
        json={
            "email": "rahul@example.com",
            "password": "MyStrongPassword123",
        },
        headers=admin_headers,
    )

    response = client.get(
        f"/api/v1/companies/{admin_company_id}/users",
        headers=admin_headers,
    )

    assert response.status_code == 200

    users = response.json()

    # The list includes both the admin and the staff user.
    assert len(users) == 2

    emails = [user["email"] for user in users]

    assert "rahul@example.com" in emails
    assert "admin-test@example.com" in emails


# --------------------------------------------------
# TEST 5: GET USER SUCCESSFULLY
# --------------------------------------------------


def test_get_user_successfully(
    client: TestClient,
    admin_headers: dict,
    admin_company_id: int,
):
    create_response = client.post(
        f"/api/v1/companies/{admin_company_id}/users",
        json={
            "email": "rahul@example.com",
            "password": "MyStrongPassword123",
        },
        headers=admin_headers,
    )

    assert create_response.status_code == 201

    user_id = create_response.json()["id"]

    response = client.get(
        f"/api/v1/users/{user_id}",
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == user_id
    assert response.json()["email"] == "rahul@example.com"


# --------------------------------------------------
# TEST 6: GET NONEXISTENT USER
# --------------------------------------------------


def test_get_nonexistent_user(
    client: TestClient,
    admin_headers: dict,
):
    response = client.get(
        "/api/v1/users/999999",
        headers=admin_headers,
    )

    assert response.status_code == 404


# --------------------------------------------------
# TEST 7: INVALID EMAIL
# --------------------------------------------------


def test_invalid_email(
    client: TestClient,
    admin_headers: dict,
    admin_company_id: int,
):
    response = client.post(
        f"/api/v1/companies/{admin_company_id}/users",
        json={
            "email": "invalid-email",
            "password": "MyStrongPassword123",
        },
        headers=admin_headers,
    )

    assert response.status_code == 422


# --------------------------------------------------
# TEST 8: SHORT PASSWORD
# --------------------------------------------------


def test_short_password(
    client: TestClient,
    admin_headers: dict,
    admin_company_id: int,
):
    response = client.post(
        f"/api/v1/companies/{admin_company_id}/users",
        json={
            "email": "rahul@example.com",
            "password": "123",
        },
        headers=admin_headers,
    )

    assert response.status_code == 422


# --------------------------------------------------
# TEST 9: PASSWORD STORED AS ARGON2 HASH
# --------------------------------------------------


def test_password_is_stored_as_argon2_hash(
    client: TestClient,
    admin_headers: dict,
    admin_company_id: int,
):
    password = "MyStrongPassword123"

    response = client.post(
        f"/api/v1/companies/{admin_company_id}/users",
        json={
            "email": "secure@example.com",
            "password": password,
        },
        headers=admin_headers,
    )

    assert response.status_code == 201

    override_get_db = fastapi_app.dependency_overrides[get_db]
    db_generator = override_get_db()
    db = next(db_generator)

    try:
        user = db.scalar(select(User).where(User.email == "secure@example.com"))

        assert user is not None
        assert user.password_hash != password

        assert verify_password(
            password,
            user.password_hash,
        )

        assert user.password_hash.startswith("$argon2")

    finally:
        db_generator.close()


# --------------------------------------------------
# TEST 10: CLIENT CANNOT ASSIGN ADMIN ROLE
# --------------------------------------------------


def test_client_cannot_assign_admin_role(
    client: TestClient,
    admin_headers: dict,
    admin_company_id: int,
):
    response = client.post(
        f"/api/v1/companies/{admin_company_id}/users",
        json={
            "email": "attacker@example.com",
            "password": "MyStrongPassword123",
            "role": "admin",
        },
        headers=admin_headers,
    )

    assert response.status_code == 422


def test_admin_cannot_list_another_company_users(
    client: TestClient,
    admin_headers: dict[str, str],
):
    # Create a different company.
    company_response = client.post(
        "/api/v1/companies/",
        json={
            "name": "Another Logistics",
            "slug": "another-logistics",
        },
    )

    assert company_response.status_code == 201

    another_company_id = company_response.json()["id"]

    # Admin belongs to the company created by admin_context.
    response = client.get(
        f"/api/v1/companies/{another_company_id}/users",
        headers=admin_headers,
    )

    assert response.status_code == 403


def test_admin_cannot_create_user_in_another_company(
    client: TestClient,
    admin_headers: dict[str, str],
):
    company_response = client.post(
        "/api/v1/companies/",
        json={
            "name": "Another Logistics",
            "slug": "another-logistics",
        },
    )

    assert company_response.status_code == 201

    another_company_id = company_response.json()["id"]

    response = client.post(
        f"/api/v1/companies/{another_company_id}/users",
        json={
            "email": "unauthorized@example.com",
            "password": "MyStrongPassword123",
        },
        headers=admin_headers,
    )

    assert response.status_code == 403
