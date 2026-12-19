"""Root API v1 router aggregating all resource routers."""
from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import admin, analytics, environment, grounds, health, locations, recommendations, stations

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(locations.router)
api_router.include_router(grounds.router)
api_router.include_router(environment.router)
api_router.include_router(stations.router)
api_router.include_router(recommendations.router)
api_router.include_router(analytics.router)
api_router.include_router(admin.router)
