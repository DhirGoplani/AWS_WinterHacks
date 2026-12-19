"""Analytics routes for hourly AQI, trends, and station coverage (Section 5.5 M/N/O)."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Query

from app.core.dependencies import get_request_id
from app.schemas.analytics import AqiTrendsData, CoverageData, HourlyAqiData
from app.schemas.common import ApiResponse, ok_response
from app.services.analytics import AnalyticsService

router = APIRouter(prefix="/analytics", tags=["analytics"])

_analytics_service = AnalyticsService()


def get_analytics_service() -> AnalyticsService:
    """Dependency provider for AnalyticsService (overridable in tests)."""
    return _analytics_service


@router.get("/aqi/hourly", response_model=ApiResponse[HourlyAqiData])
async def get_hourly_aqi(
    request_id: Annotated[str, Depends(get_request_id)],
    service: Annotated[AnalyticsService, Depends(get_analytics_service)],
    station_id: str = Query(..., description="Station identifier"),
    from_ts: str | None = Query(None, alias="from"),
    to_ts: str | None = Query(None, alias="to"),
) -> ApiResponse[HourlyAqiData]:
    """Return observed hourly AQI series without interpolating missing hours."""
    data = await service.get_hourly_aqi(station_id=station_id, from_ts=from_ts, to_ts=to_ts)
    return ok_response(data, request_id)


@router.get("/aqi/trends", response_model=ApiResponse[AqiTrendsData])
async def get_aqi_trends(
    request_id: Annotated[str, Depends(get_request_id)],
    service: Annotated[AnalyticsService, Depends(get_analytics_service)],
    station_id: str = Query(..., description="Station identifier"),
    from_ts: str | None = Query(None, alias="from"),
    to_ts: str | None = Query(None, alias="to"),
) -> ApiResponse[AqiTrendsData]:
    """Return historical trend summaries within retained data window."""
    data = await service.get_aqi_trends(station_id=station_id, from_ts=from_ts, to_ts=to_ts)
    return ok_response(data, request_id)


@router.get("/coverage", response_model=ApiResponse[CoverageData])
async def get_coverage(
    request_id: Annotated[str, Depends(get_request_id)],
    service: Annotated[AnalyticsService, Depends(get_analytics_service)],
    latitude: float | None = Query(None),
    longitude: float | None = Query(None),
    radius_km: float | None = Query(None, gt=0, le=50),
) -> ApiResponse[CoverageData]:
    """Return station freshness and missing-data coverage summary."""
    data = await service.get_coverage(latitude=latitude, longitude=longitude, radius_km=radius_km)
    return ok_response(data, request_id)
