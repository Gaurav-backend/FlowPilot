# FlowPilot 🚚

**A logistics and shipment monitoring REST API built with Python and FastAPI.**

FlowPilot is a backend application for managing companies, users, shipments, and shipment tracking updates. It integrates with EasyPost for external tracking, processes incoming webhooks asynchronously using Celery, and uses Redis for caching and rate limiting.

> Backend engineering portfolio project — built to demonstrate API development, database management, authentication, asynchronous processing, external API integration, and automated testing.

## Features

- **Authentication:** JWT-based authentication with secure Argon2 password hashing.
- **Authorization:** Role-based access control and company-level data isolation.
- **Shipment management:** Create, retrieve, update, delete, filter, sort, and paginate shipments.
- **External API integration:** EasyPost integration for shipment tracking.
- **Webhooks:** HMAC signature verification and idempotent event processing.
- **Background jobs:** Celery workers with automatic retries and exponential backoff.
- **Caching:** Redis caching with TTL and cache invalidation.
- **Rate limiting:** Configurable request limits using Redis.
- **Database migrations:** Alembic schema management.
- **Containerization:** Docker and Docker Compose.
- **Automated testing:** Pytest-based test suite.

## Technology Stack

| Category | Technologies |
|---|---|
| Language | Python |
| Backend | FastAPI |
| Database | PostgreSQL |
| ORM | SQLAlchemy |
| Migrations | Alembic |
| Authentication | JWT, Argon2 |
| Background jobs | Celery |
| Message broker | Redis |
| Caching | Redis |
| External API | EasyPost |
| HTTP client | HTTPX |
| Validation | Pydantic |
| Testing | Pytest |
| Containerization | Docker, Docker Compose |
| Code quality | Ruff, Mypy |

## Architecture

```text
                 Client
                   |
                   v
              FastAPI API
                   |
          +--------+--------+
          |        |        |
          v        v        v
      PostgreSQL  Redis  EasyPost
          |        |        |
          |        |        |
          +--------+        |
                            |
                     Tracking Webhook
                            |
                            v
                     Signature Check
                            |
                            v
                       Celery Queue
                            |
                            v
                       Celery Worker
                            |
                            v
                       PostgreSQL
                            |
                            v
                    Redis Cache
                    Invalidation
```

## Project Structure

```text
FlowPilot/
│
├── alembic/
│   └── versions/
│
├── app/
│   ├── api/
│   │   └── v1/
│   │       └── endpoints/
│   │
│   ├── core/
│   ├── db/
│   ├── integrations/
│   ├── middleware/
│   ├── models/
│   ├── repositories/
│   ├── schemas/
│   ├── services/
│   └── tasks/
│
├── tests/
│
├── .env.example
├── .gitignore
├── alembic.ini
├── compose.yaml
├── Dockerfile
├── pyproject.toml
└── README.md
```

## Getting Started

### Prerequisites

Install the following:

- Python 3.14 or newer.
- PostgreSQL (or Docker).
- Redis.
- Git.

### 1. Clone the repository

```bash
git clone https://github.com/Gaurav-backend/FlowPilot.git
cd FlowPilot
```

### 2. Create a virtual environment

Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```bash
python -m pip install --upgrade pip
pip install -e ".[dev]"
```

### 4. Configure environment variables

```powershell
Copy-Item .env.example .env
```

Update `.env` with your local database credentials, JWT secret, Redis settings, and EasyPost test API credentials.

Never commit `.env` or real API credentials.

### 5. Start PostgreSQL and Redis

```bash
docker compose up -d db redis
```

### 6. Run database migrations

```bash
alembic upgrade head
```

### 7. Start the FastAPI application

```bash
uvicorn app.main:app --reload
```

API documentation:

- Swagger UI: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc

### 8. Start the Celery worker

In another terminal:

```bash
celery -A app.tasks.celery_app:celery_app worker --loglevel=INFO
```

On Windows, the development worker can use:

```bash
celery -A app.tasks.celery_app:celery_app worker --loglevel=INFO --pool=solo
```

## Environment Variables

| Variable | Description |
|---|---|
| `APP_NAME` | Application name |
| `APP_ENV` | Application environment |
| `DATABASE_URL` | PostgreSQL connection URL |
| `TEST_DATABASE_URL` | Test database connection URL |
| `SECRET_KEY` | JWT signing secret |
| `REDIS_URL` | Redis connection URL |
| `REDIS_ENABLED` | Enable or disable Redis |
| `CELERY_BROKER_URL` | Celery broker URL |
| `CELERY_RESULT_BACKEND` | Celery result backend |
| `TRACKING_API_BASE_URL` | EasyPost API base URL |
| `TRACKING_API_KEY` | EasyPost API key |
| `EASYPOST_WEBHOOK_SECRET` | Webhook signature verification secret |
| `RATE_LIMIT_ENABLED` | Enable or disable rate limiting |

See `.env.example` for the complete configuration template.


## API Endpoints

All endpoints are versioned under `/api/v1`.

| Method | Endpoint | Description |
|---|---|---|
| POST | `/auth/login` | Authenticate user |
| POST | `/companies/` | Create company |
| GET | `/companies/{company_id}` | Retrieve company |
| POST | `/companies/{company_id}/users` | Create company user |
| GET | `/companies/{company_id}/users` | List company users |
| GET | `/users/me` | Retrieve current user profile |
| GET | `/users/{user_id}` | Retrieve user (admin only) |
| POST | `/companies/{company_id}/shipments` | Create shipment |
| GET | `/companies/{company_id}/shipments` | List shipments |
| GET | `/companies/{company_id}/shipments/{shipment_id}` | Retrieve shipment |
| PATCH | `/companies/{company_id}/shipments/{shipment_id}` | Update shipment |
| DELETE | `/companies/{company_id}/shipments/{shipment_id}` | Delete shipment |
| POST | `/webhooks/easypost` | Receive EasyPost webhook |

Refer to Swagger UI for request schemas, authentication requirements, and complete API documentation.


## Webhook Processing

FlowPilot uses EasyPost webhooks to receive shipment tracking updates.

Processing workflow:

1. Receive webhook request.
2. Read the original request body.
3. Verify the HMAC signature.
4. Submit the verified event to Celery.
5. Process the event in a background worker.
6. Identify the associated shipment.
7. Update shipment tracking information.
8. Record the event to prevent duplicate processing.
9. Commit database changes.
10. Invalidate relevant Redis cache entries.

The webhook endpoint returns HTTP `202 Accepted` when the event is successfully queued.

## Running Tests

Run the complete test suite:

```bash
pytest
```

Run tests with coverage:

```bash
pytest --cov=app --cov-report=term-missing
```

The project has achieved **195 passing tests** in its development test run, with approximately **91% code coverage**.

Coverage may vary as the project evolves.

## Design Principles

- Separation of concerns using routers, services, and repositories.
- Secure authentication and authorization.
- Company-level data isolation.
- Database transaction management.
- Idempotent webhook processing.
- Graceful handling of external service failures.
- Cache invalidation after successful database updates.
- Automated testing of application behavior.

## Project Status

This is a completed backend portfolio project intended for local development, learning, and demonstration.

It is not currently deployed as a hosted service.

## Author

**Gaurav Dabas**

GitHub: [YOUR_GITHUB_PROFILE](https://github.com/Gaurav-backend)

---

If you find this project useful, feel free to explore the source code and provide feedback.