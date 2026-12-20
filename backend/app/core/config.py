"""Application settings loaded from environment variables."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import List

from dotenv import load_dotenv
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Ensure AWS_ACCESS_KEY_ID / AWS_SECRET_ACCESS_KEY in backend/.env are visible to boto3
load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)


class Settings(BaseSettings):
    """Configuration for the ClearPlay FastAPI backend."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "development"
    app_name: str = "clearplay-api"
    app_version: str = "1.0.0"
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:5173"

    # AWS / DynamoDB
    aws_region: str = "ap-southeast-2"
    grounds_table: str = "grounds"
    ground_station_mapping_table: str = "ground_station_mapping"
    grounds_geohash_index: str = "geohash-index"
    grounds_status_index: str = "verification-status-index"
    aqi_stations_table: str = "aqi_stations"
    aqi_readings_table: str = "aqi_readings"
    meteo_locations_table: str = "meteo_locations"
    meteo_hourly_table: str = "meteo_hourly"
    meteo_daily_table: str = "meteo_daily"

    # External providers
    weather_provider: str = "open_meteo"
    weather_api_key: str = ""
    enable_meteo_aqi_fallback: bool = False
    geocoding_provider: str = "nominatim"
    geocoding_api_key: str = ""
    provider_timeout_seconds: float = 8.0
    provider_max_retries: int = 2

    # Search & matching defaults
    default_search_radius_km: float = 10.0
    max_search_radius_km: float = 50.0
    max_grounds_per_response: int = 50
    station_match_radius_km: float = 10.0
    max_stations_per_ground: int = 5

    # Duration bounds (minutes)
    min_duration_minutes: int = 15
    max_duration_minutes: int = 360

    # Freshness thresholds (minutes)
    fresh_minutes: int = 30
    aging_minutes: int = 60
    stale_minutes: int = 180

    # Security / logging
    admin_api_key: str = ""
    log_level: str = "INFO"

    @field_validator("aws_region")
    @classmethod
    def _strip_region(cls, value: str) -> str:
        return value.strip() or "ap-southeast-2"

    @property
    def cors_origin_list(self) -> List[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached Settings instance."""
    return Settings()
