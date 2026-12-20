"""Station lookup and nearby stations routes (Section 5.5 H & I)."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.api.v1.environment import get_environment_service
from app.core.dependencies import get_request_id
from app.schemas.common import ApiResponse, ok_response
from app.schemas.station import NearbyStationsData, StationDetail, StationHistoryData
from app.services.station import StationService

router = APIRouter(prefix="/stations", tags=["stations"])

_env_service = get_environment_service()
_station_service = StationService(
    station_repo=_env_service.station_repo,
    aqi_repo=_env_service.aqi_repo,
    aq_provider=_env_service.aq_provider,
)


def get_station_service() -> StationService:
    """Dependency provider for StationService (overridable in tests)."""
    return _station_service


@router.get("/nearby", response_model=ApiResponse[NearbyStationsData])
async def list_nearby_stations(
    request_id: Annotated[str, Depends(get_request_id)],
    service: Annotated[StationService, Depends(get_station_service)],
    latitude: float = Query(..., description="Latitude [-90, 90]"),
    longitude: float = Query(..., description="Longitude [-180, 180]"),
    radius_km: float | None = Query(None, gt=0, le=50),
    limit: int = Query(20, ge=1, le=50),
) -> ApiResponse[NearbyStationsData]:
    """Find AQI monitoring stations near coordinates with reading age and freshness."""
    data = await service.get_nearby_stations(
        latitude=latitude,
        longitude=longitude,
        radius_km=radius_km,
        limit=limit,
    )
    return ok_response(data, request_id)


@router.get("/{station_id}", response_model=ApiResponse[StationDetail])
async def get_station_detail(
    station_id: str,
    request_id: Annotated[str, Depends(get_request_id)],
    service: Annotated[StationService, Depends(get_station_service)],
) -> ApiResponse[StationDetail]:
    """Return metadata and latest observation for one monitoring station."""
    data = await service.get_station_detail(station_id)
    return ok_response(data, request_id)


@router.get("/{station_id}/history", response_model=ApiResponse[StationHistoryData])
async def get_station_history(
    station_id: str,
    request_id: Annotated[str, Depends(get_request_id)],
    service: Annotated[StationService, Depends(get_station_service)],
    from_ts: str | None = Query(None, alias="from", description="Start ISO-8601 UTC timestamp"),
    to_ts: str | None = Query(None, alias="to", description="End ISO-8601 UTC timestamp"),
    interval: str = Query("raw", pattern="^(raw)$"),
    limit: int = Query(100, ge=1, le=200),
    cursor: str | None = Query(None),
) -> ApiResponse[StationHistoryData]:
    """Return chronological station observations within the 7-day retention window."""
    _ = interval
    data = await service.get_station_history(
        station_id=station_id,
        from_ts=from_ts,
        to_ts=to_ts,
        limit=limit,
        cursor=cursor,
    )
    return ok_response(data, request_id)
