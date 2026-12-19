"""Station lookup, nearby station search, and latest observation service (Section 5.5 H/I)."""
from __future__ import annotations

import asyncio
from datetime import timedelta
from typing import Any

from fastapi import status

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.repositories.aqi import AqiRepository
from app.repositories.station import StationRepository
from app.schemas.station import (
    NearbyStationItem,
    NearbyStationsData,
    PollutantsPayload,
    StationDetail,
    StationHistoryData,
    StationHistoryPoint,
    StationReadingSummary,
)
from app.services.aqi import calculate_cpcb_aqi
from app.services.freshness import classify_freshness
from app.services.geo import decode_cursor, encode_cursor
from app.utils.datetime_utils import compute_reading_age_minutes, parse_iso_utc, to_utc_iso, utc_now
from app.utils.haversine import haversine_km, validate_coordinates

_POLLUTANT_KEYS = ("pm25", "pm10", "no2", "o3", "so2", "co", "nh3")


def extract_pollutants(reading: dict[str, Any]) -> PollutantsPayload:
    """Extract raw pollutants, keeping missing fields strictly as None (null)."""
    values: dict[str, float | None] = {}
    for key in _POLLUTANT_KEYS:
        val = reading.get(key)
        values[key] = float(val) if val is not None else None
    return PollutantsPayload(**values)


class StationService:
    """Retrieve AQI stations and their latest available readings."""

    def __init__(
        self,
        station_repo: StationRepository | None = None,
        aqi_repo: AqiRepository | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.station_repo = station_repo or StationRepository(settings=self.settings)
        self.aqi_repo = aqi_repo or AqiRepository(settings=self.settings)

    async def get_nearby_stations(
        self,
        *,
        latitude: float,
        longitude: float,
        radius_km: float | None = None,
        limit: int = 20,
    ) -> NearbyStationsData:
        lat, lon = validate_coordinates(latitude, longitude)
        effective_radius = radius_km if radius_km is not None else self.settings.default_search_radius_km
        if effective_radius <= 0 or effective_radius > self.settings.max_search_radius_km:
            raise AppError(
                code="INVALID_RADIUS",
                message=f"radius_km must be between 0 and {self.settings.max_search_radius_km}.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        all_stations = await self.station_repo.list_all()
        candidates: list[tuple[float, dict[str, Any]]] = []
        for st in all_stations:
            s_lat = st.get("latitude")
            s_lon = st.get("longitude")
            if s_lat is None or s_lon is None:
                continue
            dist = haversine_km(lat, lon, float(s_lat), float(s_lon))
            if dist <= effective_radius:
                candidates.append((dist, st))

        candidates.sort(key=lambda pair: (pair[0], str(pair[1].get("station_id", ""))))
        bounded = candidates[: max(1, min(limit, 50))]

        readings = await asyncio.gather(
            *(self.aqi_repo.get_latest_for_station(str(st["station_id"])) for _, st in bounded)
        )

        now = utc_now()
        items: list[NearbyStationItem] = []
        for (dist, st), reading in zip(bounded, readings):
            observed_at = reading.get("ts_iso") if reading else None
            age_min, malformed, future = compute_reading_age_minutes(observed_at, now=now)
            freshness = classify_freshness(
                age_min,
                is_malformed=malformed or reading is None,
                is_future_skewed=future,
                settings=self.settings,
            )
            pol = extract_pollutants(reading) if reading else None
            cpcb = calculate_cpcb_aqi(pol) if pol else None
            items.append(
                NearbyStationItem(
                    station_id=str(st["station_id"]),
                    name=str(st.get("name") or st["station_id"]),
                    city=st.get("city"),
                    state=st.get("state"),
                    latitude=float(st["latitude"]),
                    longitude=float(st["longitude"]),
                    distance_km=round(dist, 2),
                    latest_reading_at=observed_at,
                    reading_age_minutes=age_min,
                    freshness=freshness,
                    aqi=cpcb.aqi if cpcb else None,
                    aqi_category=cpcb.category if cpcb else None,
                    pollutants=pol,
                )
            )
        return NearbyStationsData(items=items)

    async def get_station_detail(self, station_id: str) -> StationDetail:
        st = await self.station_repo.get_by_id(station_id)
        if not st:
            raise AppError(
                code="STATION_NOT_FOUND",
                message=f"Station '{station_id}' was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        reading = await self.aqi_repo.get_latest_for_station(station_id)
        warnings: list[str] = []
        latest_summary: StationReadingSummary | None = None

        if reading is None:
            warnings.append("No recent non-expired readings available for this station.")
        else:
            observed_at = reading.get("ts_iso")
            age_min, malformed, future = compute_reading_age_minutes(observed_at, now=utc_now())
            freshness = classify_freshness(
                age_min,
                is_malformed=malformed,
                is_future_skewed=future,
                settings=self.settings,
            )
            if future:
                warnings.append("Station reading timestamp is in the future (clock skew detected).")
            elif malformed:
                warnings.append("Station observation timestamp is missing or malformed.")
            elif freshness in ("stale", "very_stale"):
                warnings.append(f"Latest reading is {freshness.replace('_', ' ')}.")

            pol = extract_pollutants(reading)
            cpcb = calculate_cpcb_aqi(pol)
            latest_summary = StationReadingSummary(
                observed_at=observed_at,
                reading_age_minutes=age_min,
                freshness=freshness,
                aqi=cpcb.aqi,
                aqi_category=cpcb.category,
                pollutants=pol,
            )

        return StationDetail(
            station_id=str(st["station_id"]),
            name=str(st.get("name") or st["station_id"]),
            city=st.get("city"),
            state=st.get("state"),
            latitude=st.get("latitude"),
            longitude=st.get("longitude"),
            source="cpcb_ogd",
            latest_reading=latest_summary,
            warnings=warnings,
        )

    async def get_station_history(
        self,
        *,
        station_id: str,
        from_ts: str | None = None,
        to_ts: str | None = None,
        limit: int = 100,
        cursor: str | None = None,
    ) -> StationHistoryData:
        st = await self.station_repo.get_by_id(station_id)
        if not st:
            raise AppError(
                code="STATION_NOT_FOUND",
                message=f"Station '{station_id}' was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        now = utc_now()
        retention_floor = now - timedelta(days=7)
        end_dt = parse_iso_utc(to_ts) if to_ts else now
        start_dt = parse_iso_utc(from_ts) if from_ts else (end_dt - timedelta(days=2) if end_dt else retention_floor)

        if end_dt is None or start_dt is None:
            raise AppError(
                code="INVALID_DATE_RANGE",
                message="from and to must be valid ISO-8601 timestamps.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if start_dt > end_dt:
            raise AppError(
                code="INVALID_DATE_RANGE",
                message="from timestamp must not be after to timestamp.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if (end_dt - start_dt) > timedelta(days=7):
            raise AppError(
                code="INVALID_DATE_RANGE",
                message="History queries cannot exceed the 7-day operational retention window.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        clamped_start = max(start_dt, retention_floor)
        exclusive_start_key = None
        if cursor:
            decoded = decode_cursor(cursor)
            exclusive_start_key = decoded.get("lek") if decoded else None

        rows, lek = await self.aqi_repo.get_history(
            station_id,
            to_utc_iso(clamped_start),
            to_utc_iso(end_dt),
            limit=max(1, min(limit, 200)),
            exclusive_start_key=exclusive_start_key,
        )

        points: list[StationHistoryPoint] = []
        for row in rows:
            obs = row.get("ts_iso")
            if not obs:
                continue
            pol = extract_pollutants(row)
            cpcb = calculate_cpcb_aqi(pol)
            points.append(
                StationHistoryPoint(
                    observed_at=str(obs),
                    aqi=cpcb.aqi,
                    pm25=pol.pm25,
                    pm10=pol.pm10,
                    no2=pol.no2,
                    o3=pol.o3,
                    so2=pol.so2,
                    co=pol.co,
                    nh3=pol.nh3,
                )
            )

        next_cursor = encode_cursor({"lek": lek}) if lek else None
        return StationHistoryData(station_id=station_id, items=points, next_cursor=next_cursor)
