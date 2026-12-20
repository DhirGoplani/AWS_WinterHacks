"""Pure recommendation, ranking, and explainability engine (Section 6.11 - 6.14)."""
from __future__ import annotations

import asyncio
import math
from dataclasses import dataclass
from typing import Any

from fastapi import status

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.repositories.ground import GroundRepository
from app.schemas.environment import GroundStationEvidence, WeatherAssessment
from app.schemas.recommendation import (
    AssessmentResult,
    RankingResult,
    RecommendationEnvironmentInfo,
    RecommendationEvidenceInfo,
    RecommendationGroundInfo,
    RecommendationItem,
    RecommendationLocationContext,
    RecommendationsListData,
    RecommendationStatus,
    SingleGroundRecommendationData,
)
from app.schemas.station import PollutantsPayload
from app.services.aqi import calculate_cpcb_aqi
from app.services.confidence import compute_confidence
from app.services.environment import EnvironmentService, select_primary_station
from app.services.ground import GroundService
from app.utils.datetime_utils import to_utc_iso, utc_now
from app.utils.haversine import haversine_km, validate_coordinates

PRACTICE_NOTICE = (
    "Assessment uses the latest available conditions; conditions may change during your practice session."
)


@dataclass
class GroundEvaluationInput:
    """Pure input bundle for evaluating one cricket ground (no DB dependency)."""

    ground: dict[str, Any]
    stations: list[GroundStationEvidence]
    weather: WeatherAssessment


def validate_duration_minutes(duration_minutes: int, settings: Settings | None = None) -> int:
    """Validate custom practice duration within configurable bounds (15-360 min)."""
    cfg = settings or get_settings()
    if duration_minutes < cfg.min_duration_minutes or duration_minutes > cfg.max_duration_minutes:
        raise AppError(
            code="INVALID_DURATION",
            message=(
                f"duration_minutes must be between {cfg.min_duration_minutes} "
                f"and {cfg.max_duration_minutes}."
            ),
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return duration_minutes


def _access_score(access_type: str, access_verified: bool) -> float:
    if access_type == "public" and access_verified:
        return 100.0
    if access_type == "public":
        return 75.0
    if access_type == "unknown":
        return 40.0
    return 10.0  # private / restricted


def _environmental_score(aqi: float | None) -> float:
    if aqi is None:
        return 0.0
    if aqi <= 50:
        return 100.0
    if aqi <= 100:
        return 80.0
    if aqi <= 200:
        return 55.0
    if aqi <= 300:
        return 25.0
    if aqi <= 400:
        return 10.0
    return 0.0


def _proximity_score(distance_km: float) -> float:
    return round(100.0 * math.exp(-max(0.0, distance_km) / 5.0), 1)


def _is_eligible_ground(ground: dict[str, Any]) -> bool:
    lat = ground.get("latitude")
    lon = ground.get("longitude")
    if lat is None or lon is None:
        return False
    if not (-90.0 <= float(lat) <= 90.0) or not (-180.0 <= float(lon) <= 180.0):
        return False
    if ground.get("verification_status") == "rejected":
        return False
    return True


def evaluate_ground(
    item: GroundEvaluationInput,
    *,
    user_lat: float,
    user_lon: float,
) -> RecommendationItem:
    """Evaluate and score one eligible ground with full explainability."""
    g = item.ground
    g_lat = float(g["latitude"])
    g_lon = float(g["longitude"])
    user_distance_km = round(haversine_km(user_lat, user_lon, g_lat, g_lon), 2)

    access_type = str(g.get("access_type") or "unknown")
    access_verified = bool(g.get("access_verified", False))
    verification_status = str(g.get("verification_status") or "pending")
    ground_type = str(g.get("ground_type") or "other")

    primary = select_primary_station(item.stations)
    confidence, agreement = compute_confidence(primary, item.stations)

    aqi_val: float | None = None
    aqi_cat: str | None = None
    dominant_pol: str | None = None
    pollutants = PollutantsPayload()
    cpcb_warnings: list[str] = []

    is_open_meteo_fallback = bool(primary and primary.station_id.startswith("open_meteo__"))
    if primary and primary.pollutants and primary.freshness != "unknown":
        pollutants = primary.pollutants
        cpcb = calculate_cpcb_aqi(pollutants, co_unit="mg/m3" if is_open_meteo_fallback else None)
        aqi_val = cpcb.aqi
        aqi_cat = cpcb.category
        dominant_pol = cpcb.dominant_pollutant
        cpcb_warnings = cpcb.warnings

    reasons: list[str] = []
    warnings: list[str] = []

    if primary is None:
        warnings.append("No nearby AQI monitoring station available")
    else:
        if is_open_meteo_fallback:
            reasons.append("Open-Meteo modeled air quality at ground coordinates")
            warnings.append("CPCB station feed is very stale/unavailable; showing Open-Meteo modeled air quality.")
        else:
            reasons.append(f"Nearest station {primary.distance_km:.1f} km away")
        if primary.reading_age_minutes is not None:
            reasons.append(f"Reading {int(round(primary.reading_age_minutes))} minutes old")
        if primary.freshness in ("stale", "very_stale", "unknown"):
            warnings.append(f"Station reading freshness is {primary.freshness.replace('_', ' ')}")

    if agreement.warning:
        warnings.append(agreement.warning)
    warnings.extend(cpcb_warnings)

    if access_type == "unknown":
        warnings.append("Ground access unverified")
    elif access_type in ("private", "restricted"):
        warnings.append("Ground is private or restricted")

    if item.weather.status != "available":
        warnings.append("Weather unavailable")
    elif item.weather.precipitation_mm is not None and item.weather.precipitation_mm >= 1.0:
        warnings.append("Active precipitation reported")

    if aqi_val is not None and aqi_val > 200:
        warnings.append(f"Air quality is {aqi_cat} (CPCB AQI {int(aqi_val)})")
    elif aqi_val is not None and aqi_val > 100:
        warnings.append(f"Elevated pollution: {aqi_cat} (CPCB AQI {int(aqi_val)})")

    # Determine assessment status (Section 6.12)
    assessment_status: RecommendationStatus
    if access_type in ("private", "restricted"):
        assessment_status = "restricted_access"
    elif primary is None or aqi_val is None:
        assessment_status = "not_assessed" if primary is None else "insufficient_data"
    elif confidence.level == "insufficient":
        assessment_status = "insufficient_data"
    elif (
        aqi_val > 100
        or confidence.level == "low"
        or access_type == "unknown"
        or primary.freshness in ("stale", "very_stale")
        or (item.weather.precipitation_mm is not None and item.weather.precipitation_mm >= 1.0)
    ):
        assessment_status = "caution"
    else:
        assessment_status = "recommended_option"

    # Compute ranking score (Section 6.11)
    prox = _proximity_score(user_distance_km)
    acc = _access_score(access_type, access_verified)
    env = _environmental_score(aqi_val)
    conf = confidence.score
    ranking_score = round(0.30 * prox + 0.25 * acc + 0.25 * env + 0.20 * conf, 1)

    # Penalize restricted/unassessed items in ranking so practical verified options surface first
    if assessment_status == "restricted_access":
        ranking_score = round(min(ranking_score, 35.0), 1)
    elif assessment_status in ("not_assessed", "insufficient_data"):
        ranking_score = round(min(ranking_score, 40.0), 1)

    ranking_reasons: list[str] = []
    if user_distance_km <= 3.0:
        ranking_reasons.append("Close to selected location")
    if access_type == "public" and access_verified:
        ranking_reasons.append("Verified public access")
    elif access_type == "unknown":
        ranking_reasons.append("Access unverified penalty applied")
    elif access_type in ("private", "restricted"):
        ranking_reasons.append("Restricted access penalty applied")

    if primary and primary.freshness == "fresh":
        ranking_reasons.append("Recent reading")
    if aqi_cat in ("Good", "Satisfactory"):
        ranking_reasons.append(f"CPCB AQI {aqi_cat}")

    return RecommendationItem(
        rank=0,
        ground=RecommendationGroundInfo(
            ground_id=str(g["ground_id"]),
            ground_name=str(g["ground_name"]),
            latitude=g_lat,
            longitude=g_lon,
            distance_km=user_distance_km,
            ground_type=ground_type,
            access_type=access_type,
            access_verified=access_verified,
            verification_status=verification_status,
        ),
        environment=RecommendationEnvironmentInfo(
            aqi=aqi_val,
            aqi_category=aqi_cat,
            aqi_standard="CPCB_NAQI",
            dominant_pollutant=dominant_pol,
            pollutants=pollutants,
            weather_status=item.weather.status,
            temperature_c=item.weather.temperature_c,
            humidity_percent=item.weather.humidity_percent,
            wind_speed=item.weather.wind_speed,
            wind_speed_unit=item.weather.wind_speed_unit,
            condition=item.weather.condition,
        ),
        evidence=RecommendationEvidenceInfo(
            station_id=primary.station_id if primary else None,
            station_name=primary.station_name if primary else None,
            station_distance_km=primary.distance_km if primary else None,
            distance_band=primary.distance_band if primary else "unknown",
            reading_age_minutes=primary.reading_age_minutes if primary else None,
            latest_reading_at=primary.latest_reading_at if primary else None,
            freshness=primary.freshness if primary else "unknown",
            nearby_station_count=len(item.stations),
            stations_used_for_agreement=agreement.stations_used,
        ),
        confidence=confidence,
        assessment=AssessmentResult(
            status=assessment_status,
            reasons=reasons,
            warnings=warnings,
        ),
        ranking=RankingResult(
            score=ranking_score,
            reasons=ranking_reasons,
        ),
    )


def rank_recommendations(
    evaluations: list[GroundEvaluationInput],
    *,
    user_lat: float,
    user_lon: float,
    duration_minutes: int,
    location_label: str | None = None,
    settings: Settings | None = None,
) -> RecommendationsListData:
    """Pure entrypoint: filter ineligible grounds, score, rank, and explain."""
    valid_duration = validate_duration_minutes(duration_minutes, settings=settings)

    eligible: list[GroundEvaluationInput] = []
    excluded_count = 0
    for ev in evaluations:
        if _is_eligible_ground(ev.ground):
            eligible.append(ev)
        else:
            excluded_count += 1

    scored = [evaluate_ground(ev, user_lat=user_lat, user_lon=user_lon) for ev in eligible]
    scored.sort(key=lambda item: (-item.ranking.score, item.ground.distance_km, item.ground.ground_id))

    ranked_items = [item.model_copy(update={"rank": idx + 1}) for idx, item in enumerate(scored)]

    data_warnings: list[str] = []
    if ranked_items and all(item.environment.weather_status != "available" for item in ranked_items):
        data_warnings.append("Weather data is currently unavailable across candidates.")
    if ranked_items and all(item.confidence.level == "insufficient" for item in ranked_items):
        data_warnings.append("All candidate grounds currently have insufficient environmental evidence.")

    return RecommendationsListData(
        generated_at=to_utc_iso(utc_now()),
        location=RecommendationLocationContext(
            latitude=user_lat,
            longitude=user_lon,
            label=location_label,
        ),
        duration_minutes=valid_duration,
        assessment_type="current_conditions",
        notice=PRACTICE_NOTICE,
        items=ranked_items,
        excluded_count=excluded_count,
        data_warnings=data_warnings,
    )


def build_single_ground_recommendation(
    evaluation: GroundEvaluationInput,
    *,
    duration_minutes: int,
    user_lat: float | None = None,
    user_lon: float | None = None,
    settings: Settings | None = None,
) -> SingleGroundRecommendationData:
    """Evaluate one ground in detail for GET /api/v1/recommendations/{ground_id}."""
    valid_duration = validate_duration_minutes(duration_minutes, settings=settings)
    ref_lat = user_lat if user_lat is not None else float(evaluation.ground["latitude"])
    ref_lon = user_lon if user_lon is not None else float(evaluation.ground["longitude"])
    item = evaluate_ground(evaluation, user_lat=ref_lat, user_lon=ref_lon)

    return SingleGroundRecommendationData(
        generated_at=to_utc_iso(utc_now()),
        duration_minutes=valid_duration,
        assessment_type="current_conditions",
        notice=PRACTICE_NOTICE,
        ground=item.ground,
        environment=item.environment,
        weather=evaluation.weather,
        evidence=item.evidence,
        candidate_stations=evaluation.stations,
        confidence=item.confidence,
        assessment=item.assessment,
        ranking=item.ranking,
    )


class RecommendationService:
    """Orchestrate ground lookup, station/weather fetching, and pure ranking."""

    def __init__(
        self,
        ground_repo: GroundRepository | None = None,
        environment_service: EnvironmentService | None = None,
        ground_service: GroundService | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        if ground_service is not None:
            self.ground_service = ground_service
            self.ground_repo = ground_service.ground_repo
        else:
            self.ground_repo = ground_repo or GroundRepository(settings=self.settings)
            self.ground_service = GroundService(ground_repo=self.ground_repo, settings=self.settings)
        self.environment_service = environment_service or EnvironmentService(settings=self.settings)

    async def recommend_for_location(
        self,
        *,
        latitude: float,
        longitude: float,
        radius_km: float | None = None,
        duration_minutes: int = 60,
        location_label: str | None = None,
        ground_type: str | None = None,
        access_type: str | None = None,
    ) -> RecommendationsListData:
        lat, lon = validate_coordinates(latitude, longitude)
        validate_duration_minutes(duration_minutes, settings=self.settings)

        effective_radius = radius_km if radius_km is not None else self.settings.default_search_radius_km
        if effective_radius <= 0 or effective_radius > self.settings.max_search_radius_km:
            raise AppError(
                code="INVALID_RADIUS",
                message=f"radius_km must be between 0 and {self.settings.max_search_radius_km}.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        deduped, _ = await asyncio.gather(
            self.ground_service.discover_candidates(lat, lon, effective_radius),
            self.environment_service.station_repo.list_all(),
        )

        in_radius: list[dict[str, Any]] = []
        for g in deduped:
            g_lat = g.get("latitude")
            g_lon = g.get("longitude")
            if g_lat is None or g_lon is None:
                in_radius.append(g)  # passed to engine so invalid-coord items count in excluded_count
                continue
            if ground_type and g.get("ground_type") != ground_type:
                continue
            if access_type and g.get("access_type") != access_type:
                continue
            if haversine_km(lat, lon, float(g_lat), float(g_lon)) <= effective_radius:
                in_radius.append(g)

        eligible_for_io = sorted(
            (g for g in in_radius if _is_eligible_ground(g)),
            key=lambda g: (
                haversine_km(lat, lon, float(g["latitude"]), float(g["longitude"])),
                str(g.get("ground_id") or ""),
            ),
        )[:25]
        weather_cells: dict[tuple[float, float], tuple[float, float]] = {}
        for g in eligible_for_io:
            cell = (round(float(g["latitude"]), 2), round(float(g["longitude"]), 2))
            weather_cells.setdefault(cell, (float(g["latitude"]), float(g["longitude"])))

        station_tasks = [self.environment_service.get_ground_stations(g) for g in eligible_for_io]
        weather_keys = list(weather_cells.keys())
        weather_tasks = [
            self.environment_service.weather_service.get_current_weather(wlat, wlon)
            for wlat, wlon in weather_cells.values()
        ]

        station_results, weather_results = await asyncio.gather(
            asyncio.gather(*station_tasks) if station_tasks else asyncio.sleep(0, result=[]),
            asyncio.gather(*weather_tasks) if weather_tasks else asyncio.sleep(0, result=[]),
        )
        weather_by_cell = dict(zip(weather_keys, weather_results))

        evaluations: list[GroundEvaluationInput] = []
        # Include ineligible items from in_radius so rank_recommendations accurately counts excluded_count
        for g in in_radius:
            if not _is_eligible_ground(g):
                evaluations.append(
                    GroundEvaluationInput(ground=g, stations=[], weather=WeatherAssessment(status="unavailable"))
                )
        for g, stations in zip(eligible_for_io, station_results):
            cell = (round(float(g["latitude"]), 2), round(float(g["longitude"]), 2))
            weather = weather_by_cell.get(cell, WeatherAssessment(status="unavailable"))
            evaluations.append(GroundEvaluationInput(ground=g, stations=stations, weather=weather))

        return rank_recommendations(
            evaluations,
            user_lat=lat,
            user_lon=lon,
            duration_minutes=duration_minutes,
            location_label=location_label,
            settings=self.settings,
        )

    async def recommend_for_ground(
        self,
        *,
        ground_id: str,
        duration_minutes: int = 60,
        user_latitude: float | None = None,
        user_longitude: float | None = None,
    ) -> SingleGroundRecommendationData:
        validate_duration_minutes(duration_minutes, settings=self.settings)
        if (user_latitude is not None) != (user_longitude is not None):
            raise AppError(
                code="INVALID_COORDINATES",
                message="Both latitude and longitude must be provided together.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        if user_latitude is not None and user_longitude is not None:
            validate_coordinates(user_latitude, user_longitude)

        ground = await self.ground_service.get_ground_raw(ground_id)
        if not ground:
            raise AppError(
                code="GROUND_NOT_FOUND",
                message=f"Ground '{ground_id}' was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )

        stations, weather = await asyncio.gather(
            self.environment_service.get_ground_stations(ground),
            self.environment_service.weather_service.get_current_weather(
                float(ground["latitude"]), float(ground["longitude"])
            ),
        )
        return build_single_ground_recommendation(
            GroundEvaluationInput(ground=ground, stations=stations, weather=weather),
            duration_minutes=duration_minutes,
            user_lat=user_latitude,
            user_lon=user_longitude,
            settings=self.settings,
        )
