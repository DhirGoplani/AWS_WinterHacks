"""Recommendation and explainability schemas (Section 5.5 K/L & 6.7/6.11-6.14)."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel

from app.schemas.environment import GroundStationEvidence, WeatherAssessment
from app.schemas.station import PollutantsPayload

ConfidenceLevel = Literal["high", "medium", "low", "insufficient"]
RecommendationStatus = Literal[
    "recommended_option",
    "caution",
    "insufficient_data",
    "restricted_access",
    "not_assessed",
]


class RecommendationGroundInfo(BaseModel):
    """Ground summary inside a recommendation item."""

    ground_id: str
    ground_name: str
    latitude: float | None = None
    longitude: float | None = None
    distance_km: float
    ground_type: str
    access_type: str
    access_verified: bool
    verification_status: str


class RecommendationEnvironmentInfo(BaseModel):
    """Condensed environmental snapshot for recommendation cards."""

    aqi: float | None = None
    aqi_category: str | None = None
    aqi_standard: str = "CPCB_NAQI"
    dominant_pollutant: str | None = None
    pollutants: PollutantsPayload = PollutantsPayload()
    weather_status: str = "unavailable"
    temperature_c: float | None = None
    humidity_percent: float | None = None
    wind_speed: float | None = None
    wind_speed_unit: str | None = None
    condition: str | None = None


class RecommendationEvidenceInfo(BaseModel):
    """Primary station evidence and station-count context."""

    station_id: str | None = None
    station_name: str | None = None
    station_distance_km: float | None = None
    distance_band: str = "unknown"
    reading_age_minutes: float | None = None
    latest_reading_at: str | None = None
    freshness: str = "unknown"
    nearby_station_count: int = 0
    stations_used_for_agreement: int = 0


class ConfidenceComponents(BaseModel):
    """Transparent sub-scores contributing to confidence (each 0-100 or None)."""

    freshness_score: float
    distance_score: float
    station_agreement_score: float | None = None
    completeness_score: float


class ConfidenceResult(BaseModel):
    """Confidence in evidence quality (never environmental safety)."""

    score: float
    level: ConfidenceLevel
    reasons: list[str] = []
    components: ConfidenceComponents


class AssessmentResult(BaseModel):
    """Suitability assessment status with explainable reasons and warnings."""

    status: RecommendationStatus
    reasons: list[str] = []
    warnings: list[str] = []


class RankingResult(BaseModel):
    """Transparent ranking score and component explanations."""

    score: float
    reasons: list[str] = []


class RecommendationItem(BaseModel):
    """Single ranked ground recommendation."""

    rank: int
    ground: RecommendationGroundInfo
    environment: RecommendationEnvironmentInfo
    evidence: RecommendationEvidenceInfo
    confidence: ConfidenceResult
    assessment: AssessmentResult
    ranking: RankingResult


class RecommendationLocationContext(BaseModel):
    """User-selected search location metadata."""

    latitude: float
    longitude: float
    label: str | None = None


class RecommendationsListData(BaseModel):
    """Payload for GET /api/v1/recommendations."""

    generated_at: str
    location: RecommendationLocationContext
    duration_minutes: int
    assessment_type: str = "current_conditions"
    notice: str = "Assessment uses the latest available conditions; conditions may change during your practice session."
    items: list[RecommendationItem]
    excluded_count: int = 0
    data_warnings: list[str] = []


class SingleGroundRecommendationData(BaseModel):
    """Payload for GET /api/v1/recommendations/{ground_id}."""

    generated_at: str
    duration_minutes: int
    assessment_type: str = "current_conditions"
    notice: str = "Assessment uses the latest available conditions; conditions may change during your practice session."
    ground: RecommendationGroundInfo
    environment: RecommendationEnvironmentInfo
    weather: WeatherAssessment
    evidence: RecommendationEvidenceInfo
    candidate_stations: list[GroundStationEvidence]
    confidence: ConfidenceResult
    assessment: AssessmentResult
    ranking: RankingResult
