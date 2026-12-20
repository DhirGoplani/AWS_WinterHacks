"""Configured Open-Meteo current weather provider with caching and safe fallback."""
from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.providers.weather.base import WeatherProvider
from app.schemas.environment import WeatherAssessment

OPEN_METEO_FORECAST_URL = "https://api.open-meteo.com/v1/forecast"

_WMO_CONDITIONS = {
    0: "clear",
    1: "mainly_clear",
    2: "partly_cloudy",
    3: "overcast",
    45: "fog",
    48: "fog",
    51: "light_drizzle",
    53: "drizzle",
    55: "heavy_drizzle",
    61: "light_rain",
    63: "rain",
    65: "heavy_rain",
    80: "rain_showers",
    95: "thunderstorm",
}


class OpenMeteoWeatherProvider(WeatherProvider):
    """Fetch current weather from Open-Meteo without ever fabricating values on failure."""

    def __init__(
        self,
        settings: Settings | None = None,
        client: httpx.AsyncClient | None = None,
        cache_ttl_seconds: int = 600,
    ) -> None:
        self.settings = settings or get_settings()
        self._client = client
        self._shared_client: httpx.AsyncClient | None = None
        self._cache_ttl_seconds = cache_ttl_seconds
        self._cache: dict[tuple[float, float], tuple[float, WeatherAssessment]] = {}
        self._inflight: dict[tuple[float, float], asyncio.Task[WeatherAssessment]] = {}

    async def get_current_weather(self, latitude: float, longitude: float) -> WeatherAssessment:
        cell_key = (round(latitude, 2), round(longitude, 2))
        now = time.monotonic()
        if cell_key in self._cache:
            cached_at, cached_val = self._cache[cell_key]
            if (now - cached_at) < self._cache_ttl_seconds:
                return cached_val

        task = self._inflight.get(cell_key)
        if task is None:
            task = asyncio.create_task(self._fetch_cell(latitude, longitude, cell_key))
            self._inflight[cell_key] = task
        try:
            return await task
        finally:
            if self._inflight.get(cell_key) is task:
                self._inflight.pop(cell_key, None)

    async def _fetch_cell(
        self, latitude: float, longitude: float, cell_key: tuple[float, float]
    ) -> WeatherAssessment:
        now = time.monotonic()

        params = {
            "latitude": latitude,
            "longitude": longitude,
            "current": "temperature_2m,relative_humidity_2m,precipitation,weather_code,wind_speed_10m",
            "timezone": "GMT",
        }
        headers = {"User-Agent": f"{self.settings.app_name}/1.0"}

        try:
            client = self._client
            if client is None:
                if self._shared_client is None or self._shared_client.is_closed:
                    self._shared_client = httpx.AsyncClient(timeout=self.settings.provider_timeout_seconds)
                client = self._shared_client
            resp = await client.get(OPEN_METEO_FORECAST_URL, params=params, headers=headers)
            if resp.status_code >= 400:
                return WeatherAssessment(source="open_meteo", status="unavailable")
            payload: dict[str, Any] = resp.json()
        except (httpx.HTTPError, ValueError):
            return WeatherAssessment(source="open_meteo", status="unavailable")

        current = payload.get("current") or {}
        units = payload.get("current_units") or {}
        obs_raw = current.get("time")
        obs_iso = f"{obs_raw}:00Z" if isinstance(obs_raw, str) and len(obs_raw) == 16 else obs_raw
        code = current.get("weather_code")
        condition = _WMO_CONDITIONS.get(int(code), "unknown") if code is not None else None

        result = WeatherAssessment(
            temperature_c=current.get("temperature_2m"),
            humidity_percent=current.get("relative_humidity_2m"),
            wind_speed=current.get("wind_speed_10m"),
            wind_speed_unit=units.get("wind_speed_10m") or "km/h",
            precipitation_mm=current.get("precipitation"),
            condition=condition,
            observed_at=obs_iso,
            source="open_meteo",
            status="available" if current else "unavailable",
        )
        if result.status == "available":
            self._cache[cell_key] = (now, result)
        return result
