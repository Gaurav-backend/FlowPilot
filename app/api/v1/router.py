from fastapi import APIRouter

from app.api.v1.endpoints import auth, companies, shipments, users, webhooks

api_router = APIRouter()

api_router.include_router(companies.router)
api_router.include_router(users.router)
api_router.include_router(auth.router)
api_router.include_router(shipments.router)
api_router.include_router(webhooks.router)
