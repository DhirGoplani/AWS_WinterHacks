"""Ground search and detail routes (Section 5.5 D & E)."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.dependencies import get_request_id
from app.schemas.common import ApiResponse, ok_response
from app.schemas.ground import GroundDetail, GroundListData
from app.services.ground import GroundService

router = APIRouter(prefix="/grounds", tags=["grounds"])

_ground_service = GroundService()


def get_ground_service() -> GroundService:
    """Dependency provider for GroundService (overridable in tests)."""
    return _ground_service


@router.get("", response_model=ApiResponse[GroundListData])
async def list_grounds(
    request_id: Annotated[str, Depends(get_request_id)],
    service: Annotated[GroundService, Depends(get_ground_service)],
    latitude: float = Query(..., description="Search centre latitude [-90, 90]"),
    longitude: float = Query(..., description="Search centre longitude [-180, 180]"),
    radius_km: float | None = Query(None, gt=0, le=50),
    ground_type: str | None = Query(None),
    access_type: str | None = Query(None),
    verification_status: str | None = Query(None),
    limit: int | None = Query(None, ge=1, le=50),
    cursor: str | None = Query(None),
) -> ApiResponse[GroundListData]:
    """Discover and filter cricket grounds within a radius."""
    data = await service.search_grounds(
        latitude=latitude,
        longitude=longitude,
        radius_km=radius_km,
        ground_type=ground_type,
        access_type=access_type,
        verification_status=verification_status,
        limit=limit,
        cursor=cursor,
    )
    return ok_response(data, request_id)


@router.get("/{ground_id}", response_model=ApiResponse[GroundDetail])
async def get_ground_detail(
    ground_id: str,
    request_id: Annotated[str, Depends(get_request_id)],
    service: Annotated[GroundService, Depends(get_ground_service)],
) -> ApiResponse[GroundDetail]:
    """Fetch full details for a single cricket ground."""
    data = await service.get_ground(ground_id)
    return ok_response(data, request_id)
