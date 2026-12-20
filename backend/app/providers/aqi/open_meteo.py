"""Live Open-Meteo Air Quality fallback provider with cell caching and zero data fabrication."""
from __future__ import annotations

import asyncio
import time
from typing import Any

import httpx

from app.core.config import Settings, get_settings
from app.schemas.station import PollutantsPayload
from app.services.aqi import CpcbAqiResult, calculate_cpcb_aqi
from app.services.freshness import classify_freshness
from app.utils.datetime_utils import compute_reading_age_minutes, utc_now

OPEN_METEO_AQ_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"


def evaluate_open_meteo_aqi(
    observed_at: str | None,
    pollutants: PollutantsPayload,
    *,
    now=None,
    settings: Settings | None = None,
) -> tuple[float | None, str, CpcbAqiResult]:
    """Compute reading age, freshness, and CPCB AQI for an Open-Meteo AQ reading."""
    ref_now = now or utc_now()
    age_min, malformed, future = compute_reading_age_minutes(observed_at, now=ref_now)
    freshness = classify_freshness(
        age_min,
        is_malformed=malformed,
        is_future_skewed=future,
        settings=settings,
    )
    cpcb = calculate_cpcb_aqi(pollutants, co_unit="mg/m3")
    return age_min, freshness, cpcb


class OpenMeteoAirQualityProvider:
    """Fetch current modeled air-quality pollutants from Open-Meteo as a fallback."""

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
        self._cache: dict[tuple[float, float], tuple[float, tuple[str | None, PollutantsPayload] | None]] = {}
        self._inflight: dict[tuple[float, float], asyncio.Task[tuple[str | None, PollutantsPayload] | None]] = {}

    async def get_current_air_quality(
        self, latitude: float, longitude: float
    ) -> tuple[str | None, PollutantsPayload] | None:
        """Return (observed_at_utc_iso, PollutantsPayload) or None if unavailable."""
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
    ) -> tuple[str | None, PollutantsPayload] | None:
        now = time.monotonic()

        params = {
            "latitude": latitude,
            "longitude": longitude,
            "current": "pm2_5,pm10,nitrogen_dioxide,sulphur_dioxide,carbon_monoxide,ozone",
            "timezone": "GMT",
        }
        headers = {"User-Agent": f"{self.settings.app_name}/1.0"}

        try:
            client = self._client
            if client is None:
                if self._shared_client is None or self._shared_client.is_closed:
                    self._shared_client = httpx.AsyncClient(timeout=self.settings.provider_timeout_seconds)
                client = self._shared_client
            resp = await client.get(OPEN_METEO_AQ_URL, params=params, headers=headers)
            if resp.status_code >= 400:
                return None
            payload: dict[str, Any] = resp.json()
        except (httpx.HTTPError, ValueError):
            return None

        current = payload.get("current") or {}
        if not current:
            return None

        obs_raw = current.get("time")
        obs_iso = f"{obs_raw}:00Z" if isinstance(obs_raw, str) and len(obs_raw) == 16 else obs_raw

        def _non_neg(val: Any) -> float | None:
            try:
                num = float(val)
            except (TypeError, ValueError):
                return None
            return num if num == num and num >= 0 else None

        co_ug = _non_neg(current.get("carbon_monoxide"))
        co_mg = round(co_ug / 1000.0, 3) if co_ug is not None else None

        pollutants = PollutantsPayload(
            pm25=_non_neg(current.get("pm2_5")),
            pm10=_non_neg(current.get("pm10")),
            no2=_non_neg(current.get("nitrogen_dioxide")),
            o3=_non_neg(current.get("ozone")),
            so2=_non_neg(current.get("sulphur_dioxide")),
            co=co_mg,
            nh3=None,
        )
        result = (obs_iso, pollutants)
        self._cache[cell_key] = (now, result)
        return result
