"""Monitoring station and pollutant reading schemas (Section 5.5 H/I/J)."""
from __future__ import annotations

from pydantic import BaseModel


class PollutantsPayload(BaseModel):
    """Raw pollutant concentrations; missing values remain null, never zero."""

    pm25: float | None = None
    pm10: float | None = None
    no2: float | None = None
    o3: float | None = None
    so2: float | None = None
    co: float | None = None
    nh3: float | None = None


class NearbyStationItem(BaseModel):
    """Station item returned by GET /api/v1/stations/nearby."""

    station_id: str
    name: str
    city: str | None = None
    state: str | None = None
    latitude: float
    longitude: float
    distance_km: float
    latest_reading_at: str | None = None
    reading_age_minutes: float | None = None
    freshness: str
    aqi: float | None = None
    aqi_category: str | None = None
    pollutants: PollutantsPayload | None = None


class NearbyStationsData(BaseModel):
    """Payload for GET /api/v1/stations/nearby."""

    items: list[NearbyStationItem]


class StationReadingSummary(BaseModel):
    """Latest available observation for a station."""

    observed_at: str | None = None
    reading_age_minutes: float | None = None
    freshness: str
    aqi: float | None = None
    aqi_category: str | None = None
    pollutants: PollutantsPayload


class StationDetail(BaseModel):
    """Payload for GET /api/v1/stations/{station_id}."""

    station_id: str
    name: str
    city: str | None = None
    state: str | None = None
    latitude: float | None = None
    longitude: float | None = None
    source: str = "cpcb_ogd"
    latest_reading: StationReadingSummary | None = None
    warnings: list[str] = []


class StationHistoryPoint(BaseModel):
    """Single chronological observation point for GET /api/v1/stations/{station_id}/history."""

    observed_at: str
    aqi: float | None = None
    pm25: float | None = None
    pm10: float | None = None
    no2: float | None = None
    o3: float | None = None
    so2: float | None = None
    co: float | None = None
    nh3: float | None = None


class StationHistoryData(BaseModel):
    """Paginated station history payload."""

    station_id: str
    items: list[StationHistoryPoint]
    next_cursor: str | None = None
