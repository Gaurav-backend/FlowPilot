from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api.v1.router import api_router
from app.core.config import settings
from app.db.session import engine
from app.integrations.async_redis_client import (
    create_async_redis_client,
)
from app.integrations.async_redis_rate_limiter import (
    AsyncRedisFixedWindowRateLimiter,
)
from app.middleware.rate_limit import RateLimitMiddleware


@asynccontextmanager
async def lifespan(app: FastAPI):

    redis_client = None

    app.state.redis = None
    app.state.rate_limiter = None

    try:
        if settings.rate_limit_enabled:
            if not settings.redis_enabled:
                raise RuntimeError("RATE_LIMIT_ENABLED requires REDIS_ENABLED=true")

            redis_client = create_async_redis_client()

            if redis_client is None:
                raise RuntimeError("Redis client could not be initialized.")

            app.state.redis = redis_client

            await redis_client.ping()

            is_testing = settings.app_env == "test" or getattr(
                app.state, "testing", False
            )

            if not is_testing:
                app.state.rate_limiter = AsyncRedisFixedWindowRateLimiter(
                    redis_client=redis_client,
                    max_requests=(settings.inbound_rate_limit_max_requests),
                    window_seconds=(settings.inbound_rate_limit_window_seconds),
                )

        yield

    finally:
        if redis_client is not None:
            await redis_client.aclose()


app = FastAPI(
    title=settings.app_name,
    description="Intelligent Logistics and Shipment Monitoring Platform",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(RateLimitMiddleware)

app.include_router(
    api_router,
    prefix="/api/v1",
)


@app.get("/")
def root():
    return {
        "message": "Welcome to FlowPilot API",
        "status": "running",
    }


@app.get("/health")
def health_check():
    return {
        "status": "healthy",
    }


@app.get("/ready")
def readiness_check():

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))

        return {
            "status": "ready",
            "database": "connected",
        }

    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Database connection unavailable",
        )
