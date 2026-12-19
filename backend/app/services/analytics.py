"""Historical AQI analytics and station coverage service (Section 5.5 M/N/O)."""
from __future__ import annotations

import asyncio
from collections import defaultdict
from datetime import timedelta
from statistics import mean
from typing import Any

from fastapi import status

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.repositories.aqi import AqiRepository
from app.repositories.station import StationRepository
from app.schemas.analytics import AqiTrendsData, CoverageData, HourlyAqiData, HourlyAqiPoint
from app.services.aqi import calculate_cpcb_aqi
from app.services.freshness import classify_freshness
from app.services.station import extract_pollutants
from app.utils.datetime_utils import compute_reading_age_minutes, parse_iso_utc, to_utc_iso, utc_now
from app.utils.haversine import haversine_km, validate_coordinates


class AnalyticsService:
    """Compute observed hourly series, trends, and station coverage summaries."""

    def __init__(
        self,
        station_repo: StationRepository | None = None,
        aqi_repo: AqiRepository | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.station_repo = station_repo or StationRepository(settings=self.settings)
        self.aqi_repo = aqi_repo or AqiRepository(settings=self.settings)

    async def _fetch_window_rows(
        self, station_id: str, from_ts: str | None, to_ts: str | None
    ) -> tuple[str, str, list[dict[str, Any]], list[str]]:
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
        start_dt = parse_iso_utc(from_ts) if from_ts else (end_dt - timedelta(days=3) if end_dt else retention_floor)

        if start_dt is None or end_dt is None or start_dt > end_dt:
            raise AppError(
                code="INVALID_DATE_RANGE",
                message="Invalid from/to ISO-8601 date range.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        warnings: list[str] = []
        if start_dt < retention_floor:
            warnings.append("Requested start precedes 7-day operational retention; older history is unavailable.")
            start_dt = retention_floor

        start_iso = to_utc_iso(start_dt)
        end_iso = to_utc_iso(end_dt)

        all_rows: list[dict[str, Any]] = []
        lek = None
        for _ in range(10):
            rows, lek = await self.aqi_repo.get_history(
                station_id,
                start_iso,
                end_iso,
                limit=200,
                exclusive_start_key=lek,
            )
            all_rows.extend(rows)
            if not lek:
                break

        return start_iso, end_iso, all_rows, warnings

    async def get_hourly_aqi(
        self, *, station_id: str, from_ts: str | None = None, to_ts: str | None = None
    ) -> HourlyAqiData:
        start_iso, end_iso, rows, warnings = await self._fetch_window_rows(station_id, from_ts, to_ts)

        buckets: dict[str, list[tuple[float | None, float | None, float | None]]] = defaultdict(list)
        for row in rows:
            dt = parse_iso_utc(row.get("ts_iso"))
            if dt is None:
                continue
            hour_key = to_utc_iso(dt.replace(minute=0, second=0, microsecond=0))
            pol = extract_pollutants(row)
            cpcb = calculate_cpcb_aqi(pol)
            buckets[hour_key].append((cpcb.aqi, pol.pm25, pol.pm10))

        points: list[HourlyAqiPoint] = []
        for hour_key in sorted(buckets.keys()):
            entries = buckets[hour_key]
            aqis = [e[0] for e in entries if e[0] is not None]
            pm25s = [e[1] for e in entries if e[1] is not None]
            pm10s = [e[2] for e in entries if e[2] is not None]
            points.append(
                HourlyAqiPoint(
                    hour_utc=hour_key,
                    aqi=round(mean(aqis), 1) if aqis else None,
                    pm25=round(mean(pm25s), 1) if pm25s else None,
                    pm10=round(mean(pm10s), 1) if pm10s else None,
                    observation_count=len(entries),
                )
            )

        return HourlyAqiData(
            station_id=station_id,
            from_ts=start_iso,
            to_ts=end_iso,
            retention_days=7,
            interpolated=False,
            items=points,
            warnings=warnings,
        )

    async def get_aqi_trends(
        self, *, station_id: str, from_ts: str | None = None, to_ts: str | None = None
    ) -> AqiTrendsData:
        start_iso, end_iso, rows, warnings = await self._fetch_window_rows(station_id, from_ts, to_ts)

        aqis: list[float] = []
        pm25s: list[float] = []
        pm10s: list[float] = []
        for row in rows:
            pol = extract_pollutants(row)
            cpcb = calculate_cpcb_aqi(pol)
            if cpcb.aqi is not None:
                aqis.append(cpcb.aqi)
            if pol.pm25 is not None:
                pm25s.append(pol.pm25)
            if pol.pm10 is not None:
                pm10s.append(pol.pm10)

        if not rows:
            warnings.append("No retained observations found in this window.")

        return AqiTrendsData(
            station_id=station_id,
            window_start=start_iso,
            window_end=end_iso,
            observation_count=len(rows),
            aqi_min=min(aqis) if aqis else None,
            aqi_max=max(aqis) if aqis else None,
            aqi_avg=round(mean(aqis), 1) if aqis else None,
            pm25_avg=round(mean(pm25s), 1) if pm25s else None,
            pm10_avg=round(mean(pm10s), 1) if pm10s else None,
            warnings=warnings,
        )

    async def get_coverage(
        self,
        *,
        latitude: float | None = None,
        longitude: float | None = None,
        radius_km: float | None = None,
        max_evaluate: int = 50,
    ) -> CoverageData:
        all_stations = await self.station_repo.list_all()
        target_stations = all_stations

        if latitude is not None or longitude is not None:
            if latitude is None or longitude is None:
                raise AppError(
                    code="INVALID_COORDINATES",
                    message="Both latitude and longitude are required when filtering coverage.",
                    status_code=status.HTTP_400_BAD_REQUEST,
                )
            lat, lon = validate_coordinates(latitude, longitude)
            rad = radius_km if radius_km is not None else self.settings.default_search_radius_km
            target_stations = [
                st
                for st in all_stations
                if st.get("latitude") is not None
                and st.get("longitude") is not None
                and haversine_km(lat, lon, float(st["latitude"]), float(st["longitude"])) <= rad
            ]

        evaluated = target_stations[:max_evaluate]
        readings = await asyncio.gather(
            *(self.aqi_repo.get_latest_for_station(str(st["station_id"])) for st in evaluated)
        )

        counts = {"fresh": 0, "aging": 0, "stale": 0, "very_stale": 0, "unknown": 0}
        now = utc_now()
        for reading in readings:
            if not reading:
                counts["unknown"] += 1
                continue
            age, malformed, future = compute_reading_age_minutes(reading.get("ts_iso"), now=now)
            label = classify_freshness(age, is_malformed=malformed, is_future_skewed=future, settings=self.settings)
            counts[label] = counts.get(label, 0) + 1

        warnings: list[str] = []
        if len(target_stations) > max_evaluate:
            warnings.append(f"Evaluated first {max_evaluate} of {len(target_stations)} stations.")

        return CoverageData(
            total_stations=len(target_stations),
            evaluated_stations=len(evaluated),
            fresh_count=counts["fresh"],
            aging_count=counts["aging"],
            stale_count=counts["stale"],
            very_stale_count=counts["very_stale"],
            missing_or_unknown_count=counts["unknown"],
            retention_days=7,
            warnings=warnings,
        )
