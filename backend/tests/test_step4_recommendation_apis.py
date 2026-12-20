"""Step 4 API integration tests: ground stations, environment, and recommendations."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import httpx
from fastapi.testclient import TestClient

from app.api.v1.environment import get_environment_service
from app.api.v1.grounds import get_ground_service
from app.api.v1.recommendations import get_recommendation_service
from app.core.config import Settings
from app.main import create_app
from app.providers.weather.configured_provider import OpenMeteoWeatherProvider
from app.repositories.aqi import AqiRepository
from app.repositories.ground import GroundRepository
from app.repositories.mapping import GroundStationMappingRepository
from app.repositories.station import StationRepository
from app.services.environment import EnvironmentService
from app.services.ground import GroundService
from app.services.recommendation import RecommendationService
from app.services.weather import WeatherService
from app.utils.datetime_utils import to_utc_iso
from app.utils.geohash import encode as gh_encode
from tests.gsi_fakes import query_grounds_index


class _InMemoryTable:
    def __init__(self, items: list[dict]) -> None:
        self._items = items

    def get_item(self, Key: dict):
        for item in self._items:
            if all(item.get(k) == v for k, v in Key.items()):
                return {"Item": item}
        return {}

    def scan(self, **_kwargs):
        return {"Items": list(self._items)}

    def query(self, **kwargs):
        if kwargs.get("IndexName"):
            return query_grounds_index(self._items, **kwargs)
        # Support mapping query by ground_id or aqi query by station_id
        expr = kwargs.get("KeyConditionExpression")
        # Evaluate simplistic Key matching via attribute values on Boto3 ConditionBase if needed,
        # or dispatch cleanly by inspecting first item keys.
        return {"Items": list(self._items)}


class _StationAwareAqiTable:
    def __init__(self, by_station: dict[str, list[dict]]) -> None:
        self._by_station = by_station

    def query(self, **kwargs):
        # Extract station_id from boto3 ConditionExpression._values
        cond = kwargs["KeyConditionExpression"]
        station_id = cond._values[1]
        return {"Items": list(self._by_station.get(station_id, []))}


class _MappingAwareTable:
    def __init__(self, by_ground: dict[str, list[dict]]) -> None:
        self._by_ground = by_ground

    def query(self, **kwargs):
        cond = kwargs["KeyConditionExpression"]
        ground_id = cond._values[1]
        return {"Items": list(self._by_ground.get(ground_id, []))}


def _build_test_client(weather_status_code: int = 200) -> TestClient:
    now = datetime.now(timezone.utc)
    fresh_iso = to_utc_iso(now - timedelta(minutes=12))
    stale_iso = to_utc_iso(now - timedelta(minutes=240))

    grounds = [
        {
            "ground_id": "grd_fresh",
            "ground_name": "Indore Public Oval",
            "city": "Indore",
            "state": "Madhya Pradesh",
            "latitude": Decimal("22.7210"),
            "longitude": Decimal("75.8600"),
            "geohash": gh_encode(22.7210, 75.8600, 6),
            "ground_type": "cricket_ground",
            "access_type": "public",
            "access_verified": True,
            "source_type": "manual",
            "verification_status": "verified",
        },
        {
            "ground_id": "grd_stale",
            "ground_name": "Outer Stale Ground",
            "city": "Indore",
            "state": "Madhya Pradesh",
            "latitude": Decimal("22.7280"),
            "longitude": Decimal("75.8750"),
            "geohash": gh_encode(22.7280, 75.8750, 6),
            "ground_type": "cricket_ground",
            "access_type": "unknown",
            "access_verified": False,
            "source_type": "osm",
            "verification_status": "pending",
        },
        {
            "ground_id": "grd_rej",
            "ground_name": "Rejected Ground",
            "latitude": Decimal("22.7220"),
            "longitude": Decimal("75.8610"),
            "geohash": gh_encode(22.7220, 75.8610, 6),
            "ground_type": "other",
            "access_type": "unknown",
            "access_verified": False,
            "source_type": "osm",
            "verification_status": "rejected",
        },
    ]

    stations = [
        {"station_id": "st_1", "name": "Regal Square", "city": "Indore", "state": "MP", "lat": Decimal("22.720"), "lon": Decimal("75.865")},
        {"station_id": "st_2", "name": "Vijay Nagar", "city": "Indore", "state": "MP", "lat": Decimal("22.732"), "lon": Decimal("75.870")},
        {"station_id": "st_old", "name": "Outer Station", "city": "Indore", "state": "MP", "lat": Decimal("22.790"), "lon": Decimal("75.950")},
    ]

    readings_by_station = {
        "st_1": [{"station_id": "st_1", "ts_iso": fresh_iso, "pm25": Decimal("40"), "pm10": Decimal("70"), "no2": Decimal("22")}],
        "st_2": [{"station_id": "st_2", "ts_iso": fresh_iso, "pm25": Decimal("42"), "pm10": Decimal("74"), "no2": Decimal("24")}],
        "st_old": [{"station_id": "st_old", "ts_iso": stale_iso, "pm25": Decimal("45"), "pm10": Decimal("80")}],
    }

    mappings_by_ground = {
        "grd_fresh": [
            {"ground_id": "grd_fresh", "station_id": "st_1", "distance_km": Decimal("0.52")},
            {"ground_id": "grd_fresh", "station_id": "st_2", "distance_km": Decimal("1.59")},
        ],
        "grd_stale": [
            {"ground_id": "grd_stale", "station_id": "st_old", "distance_km": Decimal("10.4")},
        ],
    }

    def _weather_handler(_request: httpx.Request) -> httpx.Response:
        if weather_status_code != 200:
            return httpx.Response(weather_status_code, json={"error": True})
        return httpx.Response(
            200,
            json={
                "current": {
                    "time": "2026-12-19T07:30",
                    "temperature_2m": 24.5,
                    "relative_humidity_2m": 48,
                    "precipitation": 0.0,
                    "weather_code": 0,
                    "wind_speed_10m": 8.2,
                },
                "current_units": {"wind_speed_10m": "km/h"},
            },
        )

    weather_client = httpx.AsyncClient(transport=httpx.MockTransport(_weather_handler))
    weather_service = WeatherService(provider=OpenMeteoWeatherProvider(client=weather_client))

    ground_repo = GroundRepository(table=_InMemoryTable(grounds))
    station_repo = StationRepository(table=_InMemoryTable(stations))
    aqi_repo = AqiRepository(table=_StationAwareAqiTable(readings_by_station))
    mapping_repo = GroundStationMappingRepository(table=_MappingAwareTable(mappings_by_ground))

    env_service = EnvironmentService(
        station_repo=station_repo,
        aqi_repo=aqi_repo,
        mapping_repo=mapping_repo,
        weather_service=weather_service,
        settings=Settings(enable_meteo_aqi_fallback=False),
    )
    ground_service = GroundService(ground_repo=ground_repo)
    rec_service = RecommendationService(ground_repo=ground_repo, environment_service=env_service)

    app = create_app()
    app.dependency_overrides[get_ground_service] = lambda: ground_service
    app.dependency_overrides[get_environment_service] = lambda: env_service
    app.dependency_overrides[get_recommendation_service] = lambda: rec_service
    return TestClient(app)


def test_ground_stations_and_environment_endpoints():
    client = _build_test_client(weather_status_code=200)

    # /grounds/{id}/stations
    st_resp = client.get("/api/v1/grounds/grd_fresh/stations")
    assert st_resp.status_code == 200
    st_data = st_resp.json()["data"]
    assert st_data["ground_id"] == "grd_fresh"
    assert len(st_data["stations"]) == 2
    assert st_data["stations"][0]["station_id"] == "st_1"
    assert st_data["stations"][0]["freshness"] == "fresh"
    assert st_data["stations"][0]["aqi"] is not None

    # /grounds/{id}/environment
    env_resp = client.get("/api/v1/grounds/grd_fresh/environment")
    assert env_resp.status_code == 200
    env_data = env_resp.json()["data"]
    assert env_data["aqi"]["standard"] == "CPCB_NAQI"
    assert env_data["aqi"]["pollutants"]["pm25"] == 40.0
    assert env_data["aqi"]["pollutants"]["so2"] is None
    assert env_data["weather"]["status"] == "available"
    assert env_data["weather"]["temperature_c"] == 24.5

    # Unknown ground returns 404
    assert client.get("/api/v1/grounds/grd_missing/environment").status_code == 404


def test_environment_weather_outage_keeps_aqi_without_fabricating_weather():
    client = _build_test_client(weather_status_code=503)

    env_resp = client.get("/api/v1/grounds/grd_fresh/environment")
    assert env_resp.status_code == 200
    env_data = env_resp.json()["data"]
    assert env_data["aqi"]["value"] is not None
    assert env_data["weather"]["status"] == "unavailable"
    assert env_data["weather"]["temperature_c"] is None
    assert "Weather unavailable" in env_data["warnings"]


def test_recommendations_endpoints_and_validation():
    client = _build_test_client(weather_status_code=200)

    rec_resp = client.get(
        "/api/v1/recommendations?latitude=22.7196&longitude=75.8577&radius_km=10&duration_minutes=120&label=Indore"
    )
    assert rec_resp.status_code == 200
    rec_data = rec_resp.json()["data"]
    assert rec_data["duration_minutes"] == 120
    assert rec_data["location"]["label"] == "Indore"
    assert "conditions may change" in rec_data["notice"].lower()
    assert rec_data["excluded_count"] == 1  # grd_rej excluded

    items = rec_data["items"]
    assert len(items) == 2
    assert items[0]["rank"] == 1
    assert items[0]["ground"]["ground_id"] == "grd_fresh"
    assert items[0]["ground"]["latitude"] == 22.721
    assert items[0]["ground"]["longitude"] == 75.86
    assert items[0]["assessment"]["status"] == "recommended_option"
    assert items[0]["confidence"]["level"] == "high"
    assert len(items[0]["assessment"]["reasons"]) >= 1

    assert items[1]["ground"]["ground_id"] == "grd_stale"
    assert items[1]["assessment"]["status"] == "insufficient_data"
    assert items[1]["confidence"]["level"] == "insufficient"

    # Single ground recommendation
    single_resp = client.get("/api/v1/recommendations/grd_fresh?duration_minutes=90")
    assert single_resp.status_code == 200
    single_data = single_resp.json()["data"]
    assert single_data["ground"]["ground_id"] == "grd_fresh"
    assert len(single_data["candidate_stations"]) == 2

    # Invalid duration -> 400 INVALID_DURATION
    bad_dur = client.get("/api/v1/recommendations?latitude=22.7196&longitude=75.8577&duration_minutes=5")
    assert bad_dur.status_code == 400
    assert bad_dur.json()["error"]["code"] == "INVALID_DURATION"

    # Invalid coordinates -> 400 INVALID_COORDINATES
    bad_coords = client.get("/api/v1/recommendations?latitude=95&longitude=75.85")
    assert bad_coords.status_code == 400
    assert bad_coords.json()["error"]["code"] == "INVALID_COORDINATES"
