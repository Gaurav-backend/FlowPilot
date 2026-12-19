from datetime import UTC, datetime, timedelta

import jwt
from sqlalchemy import select

from app.core.config import settings
from app.core.security import ALGORITHM
from app.db.session import get_db
from app.main import app as fastapi_app
from app.models.user import User


def test_login_returns_valid_jwt(
    client,
    admin_headers,
    admin_company_id,
):
    registration = client.post(
        f"/api/v1/companies/{admin_company_id}/users",
        json={
            "email": "token@example.com",
            "password": "MyStrongPassword123",
        },
        headers=admin_headers,
    )

    assert registration.status_code == 201, registration.text

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "token@example.com",
            "password": "MyStrongPassword123",
        },
    )

    assert response.status_code == 200

    token = response.json()["access_token"]

    payload = jwt.decode(
        token,
        settings.secret_key.get_secret_value(),
        algorithms=[ALGORITHM],
    )

    assert payload["sub"] is not None
    assert "exp" in payload
    assert "iat" in payload


def create_company(client):
    response = client.post(
        "/api/v1/companies/",
        json={
            "name": "Test Logistics",
            "slug": "test-logistics",
        },
    )

    assert response.status_code == 201

    return response.json()["id"]


def test_login_successfully(
    client,
    admin_headers,
    admin_company_id,
):
    registration = client.post(
        f"/api/v1/companies/{admin_company_id}/users",
        json={
            "email": "login@example.com",
            "password": "MyStrongPassword123",
        },
        headers=admin_headers,
    )

    assert registration.status_code == 201, registration.text

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "login@example.com",
            "password": "MyStrongPassword123",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert "access_token" in data
    assert data["token_type"] == "bearer"


def test_login_with_wrong_password(client, admin_headers):

    company_id = create_company(client)

    client.post(
        f"/api/v1/companies/{company_id}/users",
        json={
            "email": "login@example.com",
            "password": "MyStrongPassword123",
        },
    )

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "login@example.com",
            "password": "WrongPassword123",
        },
        headers=admin_headers,
    )

    assert response.status_code == 401


def test_login_with_unknown_email(client):

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "unknown@example.com",
            "password": "MyStrongPassword123",
        },
    )

    assert response.status_code == 401

    assert response.json()["detail"] == ("Incorrect email or password")


def test_login_with_inactive_account(
    client,
    admin_headers,
    admin_company_id,
):
    registration = client.post(
        f"/api/v1/companies/{admin_company_id}/users",
        json={
            "email": "inactive@example.com",
            "password": "MyStrongPassword123",
        },
        headers=admin_headers,
    )

    assert registration.status_code == 201, registration.text

    override_get_db = fastapi_app.dependency_overrides[get_db]
    db_generator = override_get_db()
    db = next(db_generator)

    try:
        user = db.scalar(select(User).where(User.email == "inactive@example.com"))

        assert user is not None

        user.is_active = False
        db.flush()
        db.commit()

    finally:
        db_generator.close()

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": "inactive@example.com",
            "password": "MyStrongPassword123",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == ("Incorrect email or password")


def test_get_current_user_profile(
    client,
    admin_headers,
    admin_company_id,
):
    registration = client.post(
        f"/api/v1/companies/{admin_company_id}/users",
        json={
            "email": "profile@example.com",
            "password": "MyStrongPassword123",
        },
        headers=admin_headers,
    )

    assert registration.status_code == 201, registration.text

    login = client.post(
        "/api/v1/auth/login",
        json={
            "email": "profile@example.com",
            "password": "MyStrongPassword123",
        },
    )

    assert login.status_code == 200

    token = login.json()["access_token"]

    response = client.get(
        "/api/v1/users/me",
        headers={
            "Authorization": f"Bearer {token}",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["email"] == "profile@example.com"
    assert data["company_id"] == admin_company_id
    assert data["role"] == "staff"
    assert data["is_active"] is True
    assert "password_hash" not in data


def test_get_current_user_without_token(client):

    response = client.get("/api/v1/users/me")

    assert response.status_code == 401


def test_get_current_user_with_invalid_token(client):

    response = client.get(
        "/api/v1/users/me",
        headers={"Authorization": "Bearer invalid.token.value"},
    )

    assert response.status_code == 401


def test_get_current_user_with_expired_token(client):

    # Generate an already-expired JWT directly.
    expired_payload = {
        "sub": "1",
        "exp": datetime.now(UTC) - timedelta(seconds=10),
    }

    token = jwt.encode(
        expired_payload,
        settings.secret_key.get_secret_value(),
        algorithm=ALGORITHM,
    )

    response = client.get(
        "/api/v1/users/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401

    assert response.json()["detail"] == ("Invalid or expired authentication token")


def test_admin_headers_fixture_works(
    client,
    admin_headers,
):

    response = client.get(
        "/api/v1/users/me",
        headers=admin_headers,
    )

    assert response.status_code == 200
    assert response.json()["role"] == "admin"
    assert response.json()["email"] == "admin-test@example.com"
