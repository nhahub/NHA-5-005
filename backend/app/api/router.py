"""API Router: aggregates all v1 route modules."""
from fastapi import APIRouter
from app.api.v1 import auth, restaurants, menus, orders, voice, analytics, escalations

api_router = APIRouter(prefix="/api/v1")

api_router.include_router(auth.router)
api_router.include_router(restaurants.router)
api_router.include_router(menus.router)
api_router.include_router(orders.router)
api_router.include_router(voice.router)
api_router.include_router(analytics.router)
api_router.include_router(escalations.router)
