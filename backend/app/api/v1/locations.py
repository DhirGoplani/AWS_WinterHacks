"""Location search route (Section 5.5 C)."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.dependencies import get_request_id
from app.schemas.common import ApiResponse, ok_response
from app.schemas.location import LocationSearchData
from app.services.location import LocationService

router = APIRouter(prefix="/locations", tags=["locations"])

_location_service = LocationService()


def get_location_service() -> LocationService:
    """Dependency provider for LocationService (overridable in tests)."""
    return _location_service


@router.get("/search", response_model=ApiResponse[LocationSearchData])
async def search_locations(
    request_id: Annotated[str, Depends(get_request_id)],
    service: Annotated[LocationService, Depends(get_location_service)],
    q: str = Query(..., min_length=2, description="City, locality, campus, or address query"),
    limit: int = Query(5, ge=1, le=10),
) -> ApiResponse[LocationSearchData]:
    """Geocode an Indian city, locality, campus, or address via configured geocoder."""
    results = await service.search(query=q, limit=limit)
    return ok_response(LocationSearchData(results=results), request_id)
