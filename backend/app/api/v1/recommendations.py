"""Recommendation and single-ground assessment routes (Section 5.5 K & L)."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.v1.environment import get_environment_service
from app.api.v1.grounds import get_ground_service
from app.core.dependencies import get_request_id
from app.schemas.common import ApiResponse, ok_response
from app.schemas.recommendation import RecommendationsListData, SingleGroundRecommendationData
from app.services.recommendation import RecommendationService

router = APIRouter(prefix="/recommendations", tags=["recommendations"])

_recommendation_service = RecommendationService(
    ground_service=get_ground_service(),
    environment_service=get_environment_service(),
)


def get_recommendation_service() -> RecommendationService:
    """Dependency provider for RecommendationService (overridable in tests)."""
    return _recommendation_service


@router.get("", response_model=ApiResponse[RecommendationsListData])
async def get_recommendations(
    request_id: Annotated[str, Depends(get_request_id)],
    service: Annotated[RecommendationService, Depends(get_recommendation_service)],
    latitude: float = Query(..., description="User or search centre latitude [-90, 90]"),
    longitude: float = Query(..., description="User or search centre longitude [-180, 180]"),
    radius_km: float | None = Query(None, gt=0, le=50),
    duration_minutes: int = Query(60, description="Custom practice duration (15-360 minutes)"),
    label: str | None = Query(None, description="Optional human-readable location label"),
    ground_type: str | None = Query(None),
    access_type: str | None = Query(None),
) -> ApiResponse[RecommendationsListData]:
    """Rank cricket grounds near a location with transparent evidence and confidence."""
    data = await service.recommend_for_location(
        latitude=latitude,
        longitude=longitude,
        radius_km=radius_km,
        duration_minutes=duration_minutes,
        location_label=label,
        ground_type=ground_type,
        access_type=access_type,
    )
    return ok_response(data, request_id)


@router.get("/{ground_id}", response_model=ApiResponse[SingleGroundRecommendationData])
async def get_ground_recommendation(
    ground_id: str,
    request_id: Annotated[str, Depends(get_request_id)],
    service: Annotated[RecommendationService, Depends(get_recommendation_service)],
    duration_minutes: int = Query(60, description="Custom practice duration (15-360 minutes)"),
    latitude: float | None = Query(None, description="Optional user latitude for proximity"),
    longitude: float | None = Query(None, description="Optional user longitude for proximity"),
) -> ApiResponse[SingleGroundRecommendationData]:
    """Return detailed current-conditions assessment and station evidence for one ground."""
    data = await service.recommend_for_ground(
        ground_id=ground_id,
        duration_minutes=duration_minutes,
        user_latitude=latitude,
        user_longitude=longitude,
    )
    return ok_response(data, request_id)
