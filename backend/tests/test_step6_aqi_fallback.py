"""Tests for Open-Meteo Air Quality fallback when CPCB data is very stale or missing."""
from __future__ import annotations

import asyncio
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import httpx

from app.core.config import Settings
from app.providers.aqi.open_meteo import OpenMeteoAirQualityProvider
from app.repositories.aqi import AqiRepository
from app.repositories.mapping import GroundStationMappingRepository
from app.repositories.station import StationRepository
from app.schemas.environment import WeatherAssessment
from app.services.environment import EnvironmentService, assemble_ground_environment
from app.services.location import LocationService, _correct_indian_city_typo
from app.services.station import StationService
from app.utils.datetime_utils import to_utc_iso


class _StubStationsTable:
    def __init__(self, items: list[dict]) -> None:
        self._items = items

    def get_item(self, Key: dict):
        for item in self._items:
            if item.get("station_id") == Key.get("station_id"):
                return {"Item": item}
        return {}

    def scan(self, **_kwargs):
        return {"Items": list(self._items)}


class _StubMappingTable:
    def __init__(self, items: list[dict]) -> None:
        self._items = items

    def query(self, **_kwargs):
        return {"Items": list(self._items)}


class _StubAqiTable:
    def __init__(self, by_station: dict[str, list[dict]]) -> None:
        self._by_station = by_station

    def query(self, **kwargs):
        cond = kwargs["KeyConditionExpression"]
        station_id = cond._values[1]
        return {"Items": list(self._by_station.get(station_id, []))}


def _mock_aq_provider(obs_iso: str, *, status_code: int = 200) -> OpenMeteoAirQualityProvider:
    def _handler(_request: httpx.Request) -> httpx.Response:
        if status_code != 200:
            return httpx.Response(status_code, json={"error": True})
        return httpx.Response(
            200,
            json={
                "current": {
                    "time": obs_iso[:16],
                    "pm2_5": 24.0,
                    "pm10": 42.0,
                    "nitrogen_dioxide": 14.0,
                    "sulphur_dioxide": 6.0,
                    "carbon_monoxide": 300.0,
                    "ozone": 40.0,
                }
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(_handler))
    return OpenMeteoAirQualityProvider(client=client)


def test_environment_uses_open_meteo_fallback_when_cpcb_very_stale():
    now = datetime.now(timezone.utc)
    stale_iso = to_utc_iso(now - timedelta(minutes=300))
    recent_iso = to_utc_iso(now - timedelta(minutes=15))

    station = {
        "station_id": "indore__residency",
        "name": "Residency Area",
        "city": "Indore",
        "state": "Madhya Pradesh",
        "lat": Decimal("22.708"),
        "lon": Decimal("75.882"),
    }
    ground = {
        "ground_id": "grd_indore",
        "latitude": 22.7243,
        "longitude": 75.8797,
    }
    env_svc = EnvironmentService(
        station_repo=StationRepository(table=_StubStationsTable([station])),
        aqi_repo=AqiRepository(table=_StubAqiTable({"indore__residency": [{"station_id": "indore__residency", "ts_iso": stale_iso, "pm25": Decimal("46"), "pm10": Decimal("44")}]})),
        mapping_repo=GroundStationMappingRepository(table=_StubMappingTable([{"ground_id": "grd_indore", "station_id": "indore__residency", "distance_km": Decimal("1.83")}])),
        aq_provider=_mock_aq_provider(recent_iso),
        settings=Settings(enable_meteo_aqi_fallback=True),
    )

    stations = asyncio.run(env_svc.get_ground_stations(ground))
    assert stations[0].station_id.startswith("open_meteo__")
    assert stations[0].freshness == "fresh"
    assert stations[0].pollutants is not None
    assert stations[0].pollutants.co == 0.3

    env = assemble_ground_environment("grd_indore", stations, weather=WeatherAssessment())
    assert env.aqi.source == "open_meteo"
    assert env.aqi.freshness == "fresh"
    assert any("Open-Meteo" in w for w in env.warnings)


def test_environment_skips_fallback_when_cpcb_is_fresh():
    now = datetime.now(timezone.utc)
    fresh_iso = to_utc_iso(now - timedelta(minutes=10))
    recent_iso = to_utc_iso(now - timedelta(minutes=5))

    station = {
        "station_id": "st_fresh",
        "name": "Fresh Station",
        "lat": Decimal("22.708"),
        "lon": Decimal("75.882"),
    }
    ground = {"ground_id": "grd_indore", "latitude": 22.7243, "longitude": 75.8797}
    env_svc = EnvironmentService(
        station_repo=StationRepository(table=_StubStationsTable([station])),
        aqi_repo=AqiRepository(table=_StubAqiTable({"st_fresh": [{"station_id": "st_fresh", "ts_iso": fresh_iso, "pm25": Decimal("35"), "pm10": Decimal("60")}]})),
        mapping_repo=GroundStationMappingRepository(table=_StubMappingTable([{"ground_id": "grd_indore", "station_id": "st_fresh", "distance_km": Decimal("1.2")}])),
        aq_provider=_mock_aq_provider(recent_iso),
        settings=Settings(enable_meteo_aqi_fallback=True),
    )

    stations = asyncio.run(env_svc.get_ground_stations(ground))
    assert len(stations) == 1
    assert stations[0].station_id == "st_fresh"


def test_station_service_fallback_updates_nearby_and_detail():
    now = datetime.now(timezone.utc)
    stale_iso = to_utc_iso(now - timedelta(minutes=360))
    recent_iso = to_utc_iso(now - timedelta(minutes=20))

    station = {
        "station_id": "indore__residency",
        "name": "Residency Area",
        "city": "Indore",
        "state": "Madhya Pradesh",
        "lat": Decimal("22.708"),
        "lon": Decimal("75.882"),
    }
    st_svc = StationService(
        station_repo=StationRepository(table=_StubStationsTable([station])),
        aqi_repo=AqiRepository(table=_StubAqiTable({"indore__residency": [{"station_id": "indore__residency", "ts_iso": stale_iso, "pm25": Decimal("46"), "pm10": Decimal("44")}]})),
        aq_provider=_mock_aq_provider(recent_iso),
        settings=Settings(enable_meteo_aqi_fallback=True),
    )

    nearby = asyncio.run(st_svc.get_nearby_stations(latitude=22.7243, longitude=75.8797, radius_km=10))
    assert len(nearby.items) == 1
    assert nearby.items[0].freshness == "fresh"
    assert nearby.items[0].pollutants is not None
    assert nearby.items[0].pollutants.pm25 == 24.0

    detail = asyncio.run(st_svc.get_station_detail("indore__residency"))
    assert detail.source == "open_meteo"
    assert detail.latest_reading is not None
    assert detail.latest_reading.freshness == "fresh"
    assert any("Open-Meteo" in w for w in detail.warnings)


def test_location_search_corrects_common_typos():
    assert _correct_indian_city_typo("Ahemdabad") == "Ahmedabad"
    assert _correct_indian_city_typo("banglore") == "Bengaluru"

    seen_queries: list[str] = []

    def _handler(request: httpx.Request) -> httpx.Response:
        seen_queries.append(request.url.params.get("q", ""))
        return httpx.Response(
            200,
            json=[
                {
                    "display_name": "Ahmedabad, Gujarat, India",
                    "lat": "23.0216",
                    "lon": "72.5797",
                    "address": {"city": "Ahmedabad", "state": "Gujarat", "country": "India"},
                }
            ],
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(_handler))
    results = asyncio.run(LocationService(client=client).search("Ahemdabad", limit=5))
    assert seen_queries == ["Ahmedabad"]
    assert results[0].city == "Ahmedabad"


def test_location_search_filters_district_boundary_when_city_present():
    def _handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json=[
                {
                    "display_name": "Ahmedabad, Gujarat, 380001, India",
                    "category": "place",
                    "addresstype": "city",
                    "lat": "23.021537",
                    "lon": "72.580057",
                    "address": {"city": "Ahmedabad", "state": "Gujarat", "country": "India"},
                },
                {
                    "display_name": "Ahmedabad, Gujarat, India",
                    "category": "boundary",
                    "addresstype": "state_district",
                    "lat": "22.745539",
                    "lon": "72.297491",
                    "address": {"state_district": "Ahmedabad", "state": "Gujarat", "country": "India"},
                },
            ],
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(_handler))
    results = asyncio.run(LocationService(client=client).search("Ahmedabad", limit=5))
    assert len(results) == 1
    assert results[0].latitude == 23.021537
