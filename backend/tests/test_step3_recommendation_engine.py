"""Step 3 unit tests: CPCB AQI, freshness, confidence, agreement, ranking, and edge cases."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from app.core.exceptions import AppError
from app.schemas.environment import GroundStationEvidence, WeatherAssessment
from app.schemas.station import PollutantsPayload
from app.services.aqi import calculate_cpcb_aqi, cpcb_category
from app.services.confidence import compute_confidence, compute_station_agreement
from app.services.freshness import classify_distance, classify_freshness
from app.services.recommendation import (
    PRACTICE_NOTICE,
    GroundEvaluationInput,
    build_single_ground_recommendation,
    rank_recommendations,
    validate_duration_minutes,
)
from app.utils.datetime_utils import to_utc_iso


def _ev(
    station_id: str,
    distance_km: float,
    age_minutes: float | None,
    *,
    pm25: float | None = 45.0,
    pm10: float | None = 80.0,
    no2: float | None = 25.0,
    aqi: float | None = None,
    freshness_override: str | None = None,
) -> GroundStationEvidence:
    now = datetime(2026, 12, 19, 6, 0, 0, tzinfo=timezone.utc)
    ts = to_utc_iso(now - timedelta(minutes=age_minutes)) if age_minutes is not None else None
    freshness = freshness_override or classify_freshness(age_minutes)
    pollutants = PollutantsPayload(pm25=pm25, pm10=pm10, no2=no2)
    cpcb = calculate_cpcb_aqi(pollutants)
    return GroundStationEvidence(
        station_id=station_id,
        station_name=f"Station {station_id}",
        distance_km=distance_km,
        distance_band=classify_distance(distance_km),
        latest_reading_at=ts,
        reading_age_minutes=age_minutes,
        freshness=freshness,
        aqi=aqi if aqi is not None else cpcb.aqi,
        aqi_category=cpcb_category(aqi if aqi is not None else cpcb.aqi),
        pollutants=pollutants,
    )


def test_freshness_and_distance_thresholds():
    assert classify_freshness(0) == "fresh"
    assert classify_freshness(30) == "fresh"
    assert classify_freshness(31) == "aging"
    assert classify_freshness(60) == "aging"
    assert classify_freshness(61) == "stale"
    assert classify_freshness(180) == "stale"
    assert classify_freshness(181) == "very_stale"
    assert classify_freshness(None, is_malformed=True) == "unknown"
    assert classify_freshness(None, is_future_skewed=True) == "unknown"

    assert classify_distance(0.8) == "very_close"
    assert classify_distance(2.5) == "nearby"
    assert classify_distance(4.0) == "moderate"
    assert classify_distance(8.0) == "distant"
    assert classify_distance(12.0) == "very_distant"


def test_cpcb_aqi_breakpoints_and_missing_pollutants():
    # Good: pm25=20 -> 33.3, pm10=40 -> 40, no2=20 -> 25 => AQI 40 (Good)
    res_good = calculate_cpcb_aqi(PollutantsPayload(pm25=20.0, pm10=40.0, no2=20.0))
    assert res_good.aqi == 40.0
    assert res_good.category == "Good"
    assert res_good.dominant_pollutant == "pm10"
    assert res_good.meets_full_cpcb_rule is True

    # Moderate: pm25=75 -> 151 (Moderate)
    res_mod = calculate_cpcb_aqi(PollutantsPayload(pm25=75.0, pm10=90.0, no2=30.0))
    assert 150 <= res_mod.aqi <= 152
    assert res_mod.category == "Moderate"
    assert res_mod.dominant_pollutant == "pm25"

    # Partial pollutant coverage (<3 pollutants) warns but uses PM2.5 breakpoint
    res_partial = calculate_cpcb_aqi(PollutantsPayload(pm25=45.0))
    assert res_partial.aqi is not None
    assert res_partial.meets_full_cpcb_rule is False
    assert any("Partial pollutant coverage" in w for w in res_partial.warnings)

    # No PM2.5 or PM10 -> never invent AQI from gas-only average
    res_none = calculate_cpcb_aqi(PollutantsPayload(no2=30.0, so2=10.0))
    assert res_none.aqi is None
    assert res_none.category is None


def test_confidence_zero_one_and_multiple_agreeing_stations():
    # Zero stations -> insufficient
    conf0, agr0 = compute_confidence(None, [])
    assert conf0.score == 0.0
    assert conf0.level == "insufficient"
    assert agr0.score is None

    # One station (0.8 km, 12 min) -> agreement is None (not 100), so medium confidence
    st1 = _ev("s1", 0.8, 12.0, pm25=45.0, pm10=80.0, no2=25.0)
    conf1, agr1 = compute_confidence(st1, [st1])
    assert agr1.score is None
    assert conf1.components.station_agreement_score is None
    assert conf1.level == "medium"

    # Three agreeing stations with distinct readings near 0.8 km, 12 min -> High (~80+)
    st2 = _ev("s2", 1.5, 15.0, pm25=46.0, pm10=81.0, no2=26.0)
    st3 = _ev("s3", 2.1, 18.0, pm25=44.0, pm10=79.0, no2=24.0)
    conf3, agr3 = compute_confidence(st1, [st1, st2, st3])
    assert agr3.stations_used == 3
    assert agr3.score is not None and agr3.score >= 95.0
    assert conf3.level == "high"
    assert 80.0 <= conf3.score <= 90.0

    # Very stale (> 3h) cannot be high/medium confidence
    stale_st = _ev("s_old", 0.5, 240.0)
    conf_stale, _ = compute_confidence(stale_st, [stale_st])
    assert conf_stale.level == "low"


def test_station_agreement_divergent_and_shared_feed_dedupe():
    s1 = _ev("s1", 1.0, 10.0, pm25=30.0, pm10=50.0, no2=20.0, aqi=50.0)
    s2 = _ev("s2", 1.2, 12.0, pm25=180.0, pm10=260.0, no2=90.0, aqi=340.0)
    agr = compute_station_agreement([s1, s2])
    assert agr.score is not None
    assert agr.score < 30.0
    assert agr.warning is not None

    # Identical pollutant vector should not be counted twice as independent stations
    dup1 = _ev("d1", 1.0, 10.0, pm25=45.0, pm10=80.0, no2=25.0, aqi=80.0)
    dup2 = _ev("d2", 1.2, 10.0, pm25=45.0, pm10=80.0, no2=25.0, aqi=80.0)
    agr_dup = compute_station_agreement([dup1, dup2])
    assert agr_dup.score is None
    assert agr_dup.stations_used == 1


def test_duration_validation():
    assert validate_duration_minutes(15) == 15
    assert validate_duration_minutes(120) == 120
    assert validate_duration_minutes(360) == 360
    with pytest.raises(AppError) as exc_low:
        validate_duration_minutes(10)
    assert exc_low.value.code == "INVALID_DURATION"
    with pytest.raises(AppError) as exc_high:
        validate_duration_minutes(400)
    assert exc_high.value.code == "INVALID_DURATION"


def test_demo_ranking_scenario_and_weather_failure_resilience():
    user_lat, user_lon = 22.7196, 75.8577
    weather_ok = WeatherAssessment(temperature_c=24.5, humidity_percent=48.0, wind_speed=8.2, condition="clear", status="available")
    weather_down = WeatherAssessment(status="unavailable")

    # Ground 1: Public verified, nearby fresh agreeing stations, good/satisfactory air -> #1 recommended_option
    g1 = {
        "ground_id": "g_best",
        "ground_name": "Public Gymkhana Ground",
        "latitude": 22.721,
        "longitude": 75.860,
        "ground_type": "cricket_ground",
        "access_type": "public",
        "access_verified": True,
        "verification_status": "verified",
    }
    g1_stations = [
        _ev("st_a", 0.8, 12.0, pm25=40.0, pm10=70.0, no2=20.0),
        _ev("st_b", 1.4, 15.0, pm25=42.0, pm10=72.0, no2=22.0),
    ]

    # Ground 2: Unknown access, only distant & very stale station, weather down -> lower rank, insufficient_data, AQI kept
    g2 = {
        "ground_id": "g_weak",
        "ground_name": "Outer Unverified Ground",
        "latitude": 22.730,
        "longitude": 75.870,
        "ground_type": "cricket_ground",
        "access_type": "unknown",
        "access_verified": False,
        "verification_status": "pending",
    }
    g2_stations = [_ev("st_far", 12.0, 260.0, pm25=45.0, pm10=75.0, no2=20.0)]

    # Ground 3: Private/restricted -> restricted_access, penalized below public option
    g3 = {
        "ground_id": "g_priv",
        "ground_name": "Private Club Stadium",
        "latitude": 22.720,
        "longitude": 75.858,
        "ground_type": "stadium",
        "access_type": "restricted",
        "access_verified": True,
        "verification_status": "verified",
    }

    # Ground 4: Rejected -> excluded
    g4 = {
        "ground_id": "g_rej",
        "ground_name": "Rejected Plot",
        "latitude": 22.720,
        "longitude": 75.859,
        "ground_type": "other",
        "access_type": "unknown",
        "access_verified": False,
        "verification_status": "rejected",
    }

    result = rank_recommendations(
        [
            GroundEvaluationInput(ground=g2, stations=g2_stations, weather=weather_down),
            GroundEvaluationInput(ground=g3, stations=g1_stations, weather=weather_ok),
            GroundEvaluationInput(ground=g4, stations=g1_stations, weather=weather_ok),
            GroundEvaluationInput(ground=g1, stations=g1_stations, weather=weather_ok),
        ],
        user_lat=user_lat,
        user_lon=user_lon,
        duration_minutes=90,
        location_label="Indore",
    )

    assert result.excluded_count == 1
    assert result.duration_minutes == 90
    assert result.notice == PRACTICE_NOTICE
    assert [item.ground.ground_id for item in result.items] == ["g_best", "g_weak", "g_priv"]

    best = result.items[0]
    assert best.rank == 1
    assert best.assessment.status == "recommended_option"
    assert best.confidence.level in ("high", "medium")
    assert any("Nearest station" in r for r in best.assessment.reasons)

    weak = result.items[1]
    assert weak.assessment.status == "insufficient_data"
    assert weak.environment.aqi is not None  # weather failure did NOT erase valid AQI
    assert weak.environment.weather_status == "unavailable"
    assert "Weather unavailable" in weak.assessment.warnings
    assert "Ground access unverified" in weak.assessment.warnings

    priv = result.items[2]
    assert priv.assessment.status == "restricted_access"

    single = build_single_ground_recommendation(
        GroundEvaluationInput(ground=g1, stations=g1_stations, weather=weather_ok),
        duration_minutes=60,
    )
    assert single.ground.ground_id == "g_best"
    assert len(single.candidate_stations) == 2
