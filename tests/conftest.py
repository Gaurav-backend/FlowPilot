import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    create_access_token,
    get_password_hash,
)
from app.db.base import Base
from app.db.session import get_db
from app.main import app as fastapi_app
from app.models.company import Company
from app.models.user import User


@pytest.fixture(scope="session")
def test_engine():

    if not settings.test_database_url:
        pytest.fail("TEST_DATABASE_URL is not configured")

    engine = create_engine(
        settings.test_database_url,
        pool_pre_ping=True,
    )

    # Create tables in the separate test database.
    Base.metadata.create_all(bind=engine)

    yield engine

    # Remove test tables after the complete test session.
    Base.metadata.drop_all(bind=engine)

    engine.dispose()


@pytest.fixture
def client(test_engine):

    connection = test_engine.connect()
    transaction = connection.begin()

    def override_get_db():
        with Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
        ) as db:
            yield db

    fastapi_app.dependency_overrides[get_db] = override_get_db

    previous_testing = getattr(
        fastapi_app.state,
        "testing",
        False,
    )

    fastapi_app.state.testing = True

    try:
        with TestClient(fastapi_app) as test_client:
            yield test_client

    finally:
        fastapi_app.dependency_overrides.pop(get_db, None)

        fastapi_app.state.testing = previous_testing

        transaction.rollback()
        connection.close()


@pytest.fixture
def admin_context(client):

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

        admin = User(
            company_id=company.id,
            email="admin-test@example.com",
            password_hash=get_password_hash("TestAdminPassword123"),
            role="admin",
            is_active=True,
        )

        db.add(admin)
        db.flush()
        db.commit()

        access_token = create_access_token(data={"sub": str(admin.id)})

        return {
            "company_id": company.id,
            "headers": {"Authorization": f"Bearer {access_token}"},
        }

    finally:
        db_generator.close()


@pytest.fixture
def admin_headers(admin_context):
    return admin_context["headers"]


@pytest.fixture
def admin_company_id(admin_context):
    return admin_context["company_id"]


@pytest.fixture
def db_session(test_engine):
    connection = test_engine.connect()
    transaction = connection.begin()

    try:
        with Session(
            bind=connection,
            join_transaction_mode="create_savepoint",
        ) as db:
            yield db

    finally:
        transaction.rollback()
        connection.close()
