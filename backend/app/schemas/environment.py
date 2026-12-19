"""Environment assessment schemas (Section 5.5 F & G)."""
from __future__ import annotations

from pydantic import BaseModel

from app.schemas.station import PollutantsPayload


class GroundStationEvidence(BaseModel):
    """Nearby AQI station evidence attached to a ground."""

    station_id: str
    station_name: str
    distance_km: float
    distance_band: str
    latest_reading_at: str | None = None
    reading_age_minutes: float | None = None
    freshness: str
    aqi: float | None = None
    aqi_category: str | None = None
    pollutants: PollutantsPayload | None = None


class GroundStationsData(BaseModel):
    """Payload for GET /api/v1/grounds/{ground_id}/stations."""

    ground_id: str
    stations: list[GroundStationEvidence]


class AqiAssessment(BaseModel):
    """CPCB AQI assessment derived from the best nearby station evidence."""

    value: float | None = None
    category: str | None = None
    standard: str = "CPCB_NAQI"
    dominant_pollutant: str | None = None
    source: str = "cpcb_ogd"
    station_id: str | None = None
    station_distance_km: float | None = None
    reading_age_minutes: float | None = None
    freshness: str = "unknown"
    pollutants: PollutantsPayload = PollutantsPayload()


class WeatherAssessment(BaseModel):
    """Current weather context; never fabricated if provider is unavailable."""

    temperature_c: float | None = None
    humidity_percent: float | None = None
    wind_speed: float | None = None
    wind_speed_unit: str | None = None
    precipitation_mm: float | None = None
    condition: str | None = None
    observed_at: str | None = None
    source: str = "open_meteo"
    status: str = "unavailable"


class GroundEnvironmentData(BaseModel):
    """Payload for GET /api/v1/grounds/{ground_id}/environment."""

    ground_id: str
    aqi: AqiAssessment
    weather: WeatherAssessment
    warnings: list[str] = []
