"""Analytics schemas for observed hourly series, trends, and coverage (Section 5.5 M/N/O)."""
from __future__ import annotations

from pydantic import BaseModel


class HourlyAqiPoint(BaseModel):
    """Observed hourly aggregate point (no fabricated interpolation)."""

    hour_utc: str
    aqi: float | None = None
    pm25: float | None = None
    pm10: float | None = None
    observation_count: int


class HourlyAqiData(BaseModel):
    """Payload for GET /api/v1/analytics/aqi/hourly."""

    station_id: str
    from_ts: str
    to_ts: str
    retention_days: int = 7
    interpolated: bool = False
    items: list[HourlyAqiPoint]
    warnings: list[str] = []


class AqiTrendsData(BaseModel):
    """Payload for GET /api/v1/analytics/aqi/trends."""

    station_id: str
    window_start: str
    window_end: str
    observation_count: int
    aqi_min: float | None = None
    aqi_max: float | None = None
    aqi_avg: float | None = None
    pm25_avg: float | None = None
    pm10_avg: float | None = None
    note: str = "Historical patterns summarize retained observations only and are not forecasts."
    warnings: list[str] = []


class CoverageData(BaseModel):
    """Payload for GET /api/v1/analytics/coverage."""

    total_stations: int
    evaluated_stations: int
    fresh_count: int
    aging_count: int
    stale_count: int
    very_stale_count: int
    missing_or_unknown_count: int
    retention_days: int = 7
    warnings: list[str] = []
