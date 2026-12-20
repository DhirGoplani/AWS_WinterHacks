"""Ground-to-station matching and environmental assessment service (Section 6.4 & 6.9)."""
from __future__ import annotations

import asyncio
from datetime import datetime
from typing import Any

from app.core.config import Settings, get_settings
from app.providers.aqi.open_meteo import OpenMeteoAirQualityProvider, evaluate_open_meteo_aqi
from app.repositories.aqi import AqiRepository
from app.repositories.mapping import GroundStationMappingRepository
from app.repositories.station import StationRepository
from app.schemas.environment import (
    AqiAssessment,
    GroundEnvironmentData,
    GroundStationEvidence,
    WeatherAssessment,
)
from app.schemas.station import PollutantsPayload
from app.services.aqi import calculate_cpcb_aqi
from app.services.freshness import classify_distance, classify_freshness
from app.services.station import extract_pollutants
from app.services.weather import WeatherService
from app.utils.datetime_utils import compute_reading_age_minutes, utc_now
from app.utils.haversine import haversine_km


def build_station_evidence(
    station: dict[str, Any],
    distance_km: float,
    reading: dict[str, Any] | None,
    *,
    now: datetime | None = None,
    settings: Settings | None = None,
) -> GroundStationEvidence:
    """Build normalized evidence record for one station around a ground."""
    cfg = settings or get_settings()
    ref_now = now or utc_now()

    if not reading:
        return GroundStationEvidence(
            station_id=str(station["station_id"]),
            station_name=str(station.get("name") or station["station_id"]),
            distance_km=round(distance_km, 2),
            distance_band=classify_distance(distance_km),
            latest_reading_at=None,
            reading_age_minutes=None,
            freshness="unknown",
            aqi=None,
            aqi_category=None,
            pollutants=None,
        )

    observed_at = reading.get("ts_iso")
    age_min, malformed, future = compute_reading_age_minutes(observed_at, now=ref_now)
    freshness = classify_freshness(
        age_min,
        is_malformed=malformed,
        is_future_skewed=future,
        settings=cfg,
    )
    pollutants = extract_pollutants(reading)
    cpcb = calculate_cpcb_aqi(pollutants)

    return GroundStationEvidence(
        station_id=str(station["station_id"]),
        station_name=str(station.get("name") or station["station_id"]),
        distance_km=round(distance_km, 2),
        distance_band=classify_distance(distance_km),
        latest_reading_at=observed_at,
        reading_age_minutes=age_min,
        freshness=freshness,
        aqi=cpcb.aqi,
        aqi_category=cpcb.category,
        pollutants=pollutants,
    )


def select_primary_station(candidates: list[GroundStationEvidence]) -> GroundStationEvidence | None:
    """Pick best evidence station considering freshness and distance, not distance alone."""
    valid = [c for c in candidates if c.freshness != "unknown" and c.aqi is not None]
    if not valid:
        valid_any = [c for c in candidates if c.freshness != "unknown"]
        if not valid_any:
            return candidates[0] if candidates else None
        valid = valid_any

    freshness_rank = {"fresh": 0, "aging": 1, "stale": 2, "very_stale": 3, "unknown": 4}
    valid.sort(key=lambda c: (freshness_rank.get(c.freshness, 4), c.distance_km))
    return valid[0]


class EnvironmentService:
    """Match a ground to nearby AQI stations and current weather."""

    def __init__(
        self,
        station_repo: StationRepository | None = None,
        aqi_repo: AqiRepository | None = None,
        mapping_repo: GroundStationMappingRepository | None = None,
        weather_service: WeatherService | None = None,
        aq_provider: OpenMeteoAirQualityProvider | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.station_repo = station_repo or StationRepository(settings=self.settings)
        self.aqi_repo = aqi_repo or AqiRepository(settings=self.settings)
        self.mapping_repo = mapping_repo or GroundStationMappingRepository(settings=self.settings)
        self.weather_service = weather_service or WeatherService(settings=self.settings)
        self.aq_provider = aq_provider or OpenMeteoAirQualityProvider(settings=self.settings)

    async def get_ground_stations(self, ground: dict[str, Any]) -> list[GroundStationEvidence]:
        g_lat = float(ground["latitude"])
        g_lon = float(ground["longitude"])
        ground_id = str(ground["ground_id"])

        has_custom_mapping_table = getattr(self.mapping_repo, "_table", None) is not None
        mappings = (
            await self.mapping_repo.get_for_ground(ground_id)
            if (has_custom_mapping_table or not ground_id.startswith("grd_osm_"))
            else []
        )
        station_pairs: list[tuple[float, dict[str, Any]]] = []

        if mappings:
            stations_fetched = await asyncio.gather(
                *(self.station_repo.get_by_id(str(m["station_id"])) for m in mappings[: self.settings.max_stations_per_ground])
            )
            for m, st in zip(mappings, stations_fetched):
                if st:
                    station_pairs.append((float(m["distance_km"]), st))
        else:
            all_stations = await self.station_repo.list_all()
            for st in all_stations:
                if st.get("latitude") is None or st.get("longitude") is None:
                    continue
                dist = haversine_km(g_lat, g_lon, float(st["latitude"]), float(st["longitude"]))
                if dist <= self.settings.station_match_radius_km:
                    station_pairs.append((dist, st))
            station_pairs.sort(key=lambda pair: pair[0])
            station_pairs = station_pairs[: self.settings.max_stations_per_ground]

        readings = await asyncio.gather(
            *(self.aqi_repo.get_latest_for_station(str(st["station_id"])) for _, st in station_pairs)
        )
        now = utc_now()
        evidence = [
            build_station_evidence(st, dist, reading, now=now, settings=self.settings)
            for (dist, st), reading in zip(station_pairs, readings)
        ]

        has_usable_cpcb = any(
            ev.freshness in ("fresh", "aging", "stale") and ev.aqi is not None for ev in evidence
        )
        if self.settings.enable_meteo_aqi_fallback and not has_usable_cpcb:
            fallback = await self.aq_provider.get_current_air_quality(g_lat, g_lon)
            if fallback is not None:
                observed_at, pol = fallback
                age_min, freshness, cpcb = evaluate_open_meteo_aqi(
                    observed_at, pol, now=now, settings=self.settings
                )
                if cpcb.aqi is not None and freshness != "unknown":
                    evidence.insert(
                        0,
                        GroundStationEvidence(
                            station_id=f"open_meteo__{round(g_lat, 2)}_{round(g_lon, 2)}",
                            station_name="Open-Meteo Air Quality (Modeled Fallback)",
                            distance_km=0.0,
                            distance_band="very_close",
                            latest_reading_at=observed_at,
                            reading_age_minutes=age_min,
                            freshness=freshness,
                            aqi=cpcb.aqi,
                            aqi_category=cpcb.category,
                            pollutants=pol,
                        ),
                    )
        return evidence

    async def get_ground_environment(self, ground: dict[str, Any]) -> tuple[GroundEnvironmentData, list[GroundStationEvidence]]:
        stations, weather = await asyncio.gather(
            self.get_ground_stations(ground),
            self.weather_service.get_current_weather(float(ground["latitude"]), float(ground["longitude"])),
        )
        env = assemble_ground_environment(str(ground["ground_id"]), stations, weather)
        return env, stations


def assemble_ground_environment(
    ground_id: str,
    stations: list[GroundStationEvidence],
    weather: WeatherAssessment,
) -> GroundEnvironmentData:
    """Assemble AqiAssessment + WeatherAssessment + transparent warnings."""
    warnings: list[str] = []
    primary = select_primary_station(stations)

    if primary is None:
        warnings.append("No AQI monitoring station found within configured radius.")
        aqi_block = AqiAssessment()
    elif primary.freshness == "unknown" or primary.pollutants is None:
        warnings.append("Nearest AQI station has no valid recent reading.")
        aqi_block = AqiAssessment(
            station_id=primary.station_id,
            station_distance_km=primary.distance_km,
            freshness="unknown",
        )
    else:
        is_fallback = primary.station_id.startswith("open_meteo__")
        cpcb = calculate_cpcb_aqi(primary.pollutants, co_unit="mg/m3" if is_fallback else None)
        warnings.extend(cpcb.warnings)
        if is_fallback:
            warnings.append("CPCB station feed is very stale/unavailable; showing Open-Meteo modeled air quality.")
        elif primary.freshness in ("stale", "very_stale"):
            warnings.append(f"Primary station reading is {primary.freshness.replace('_', ' ')}.")
        aqi_block = AqiAssessment(
            value=cpcb.aqi,
            category=cpcb.category,
            standard="CPCB_NAQI",
            dominant_pollutant=cpcb.dominant_pollutant,
            source="open_meteo" if is_fallback else "cpcb_ogd",
            station_id=primary.station_id,
            station_distance_km=primary.distance_km,
            reading_age_minutes=primary.reading_age_minutes,
            freshness=primary.freshness,
            pollutants=primary.pollutants or PollutantsPayload(),
        )

    if weather.status != "available":
        warnings.append("Weather unavailable")

    return GroundEnvironmentData(
        ground_id=ground_id,
        aqi=aqi_block,
        weather=weather,
        warnings=warnings,
    )
