"""Step 2 tests: spatial utils, TTL/pagination repos, geocoding, grounds, and stations APIs."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api.v1.grounds import get_ground_service
from app.api.v1.locations import get_location_service
from app.api.v1.stations import get_station_service
from app.core.config import Settings
from app.main import create_app
from app.providers.ground_discovery.osm import OsmOverpassProvider
from app.repositories.aqi import AqiRepository
from app.repositories.ground import GroundRepository
from app.repositories.station import StationRepository
from app.services.geo import deduplicate_grounds
from app.services.ground import GroundService
from app.services.location import LocationService
from app.services.station import StationService
from app.utils.datetime_utils import to_utc_iso
from app.utils.geohash import decode_bounds, encode as gh_encode, neighbors as gh_neighbors, search_cells
from app.utils.haversine import haversine_km
from tests.gsi_fakes import query_grounds_index


class _FakeTable:
    """Minimal DynamoDB Table stub supporting paginated scan/query/get_item."""

    def __init__(self, items: list[dict], key_field: str = "ground_id") -> None:
        self._items = items
        self._key_field = key_field

    def get_item(self, Key: dict):
        for item in self._items:
            if all(item.get(k) == v for k, v in Key.items()):
                return {"Item": item}
        return {}

    def scan(self, **kwargs):
        start = int(kwargs.get("ExclusiveStartKey", {}).get("idx", 0))
        page = self._items[start : start + 2]
        resp: dict = {"Items": page}
        if start + 2 < len(self._items):
            resp["LastEvaluatedKey"] = {"idx": start + 2}
        return resp

    def query(self, **kwargs):
        if kwargs.get("IndexName"):
            return query_grounds_index(self._items, **kwargs)
        start = int(kwargs.get("ExclusiveStartKey", {}).get("idx", 0))
        limit = int(kwargs.get("Limit", 100))
        # Filter by station_id if present in mock items
        page = self._items[start : start + limit]
        resp: dict = {"Items": page}
        if start + limit < len(self._items):
            resp["LastEvaluatedKey"] = {"idx": start + limit}
        return resp


def test_haversine_known_points():
    # Identical point
    assert haversine_km(22.7196, 75.8577, 22.7196, 75.8577) == 0.0
    # Delhi to Mumbai great-circle distance (~1148 km)
    dist = haversine_km(28.6139, 77.2090, 19.0760, 72.8777)
    assert 1135.0 < dist < 1165.0


def test_geohash_neighbors_and_cell_boundary():
    gh = gh_encode(22.7196, 75.8577, precision=5)
    assert len(gh) == 5
    min_lat, max_lat, min_lon, max_lon = decode_bounds(gh)
    assert min_lat <= 22.7196 <= max_lat
    assert min_lon <= 75.8577 <= max_lon

    nbrs = gh_neighbors(gh)
    assert len(nbrs) == 8
    assert len(set(nbrs)) == 8

    # Point shifted slightly across cell edge must still fall into search_cells(3x3)
    edge_lat = max_lat + 0.002
    edge_gh = gh_encode(edge_lat, 75.8577, precision=5)
    cells = search_cells(22.7196, 75.8577, radius_km=10.0)
    assert edge_gh in cells


def test_ground_deduplication():
    items = [
        {"ground_id": "g1", "ground_name": "Holkar Stadium", "latitude": 22.7243, "longitude": 75.8797, "source_reference": "osm:way/1"},
        {"ground_id": "g2", "ground_name": "Holkar Stadium Duplicate Ref", "latitude": 22.7244, "longitude": 75.8798, "source_reference": "osm:way/1"},
        {"ground_id": "g3", "ground_name": "Holkar Stadium Nets", "latitude": 22.7245, "longitude": 75.8799, "source_reference": "osm:way/2"},
        {"ground_id": "g4", "ground_name": "Residency Gymkhana", "latitude": 22.7072, "longitude": 75.8819, "source_reference": "osm:way/3"},
    ]
    deduped = deduplicate_grounds(items)
    assert [g["ground_id"] for g in deduped] == ["g1", "g4"]


def test_aqi_repo_strict_ttl_and_pagination():
    now_epoch = 1_800_000_000
    items = [
        {"station_id": "s1", "ts_iso": "2026-12-19T04:00:00Z", "pm25": Decimal("80"), "ttl": Decimal(str(now_epoch - 60))},
        {"station_id": "s1", "ts_iso": "2026-12-19T03:00:00Z", "pm25": Decimal("72.5"), "ttl": Decimal(str(now_epoch + 3600))},
        {"station_id": "s1", "ts_iso": "2026-12-19T02:00:00Z", "pm25": Decimal("65"), "ttl": Decimal(str(now_epoch + 7200))},
    ]
    repo = AqiRepository(table=_FakeTable(items))
    latest = repo.get_latest_for_station_sync("s1", now_epoch=now_epoch)
    assert latest is not None
    assert latest["ts_iso"] == "2026-12-19T03:00:00Z"
    assert latest["pm25"] == 72.5

    page1, lek = repo.get_history_sync("s1", "2026-12-19T00:00:00Z", "2026-12-19T05:00:00Z", limit=2, now_epoch=now_epoch)
    assert len(page1) == 1  # first expired item filtered out
    assert lek == {"idx": 2}
    page2, lek2 = repo.get_history_sync("s1", "2026-12-19T00:00:00Z", "2026-12-19T05:00:00Z", limit=2, exclusive_start_key=lek, now_epoch=now_epoch)
    assert len(page2) == 1
    assert lek2 is None


@pytest.mark.anyio
async def test_osm_overpass_filters_non_cricket_and_sets_unknown_access():
    sample_overpass = {
        "elements": [
            {"type": "way", "id": 101, "center": {"lat": 22.72, "lon": 75.86}, "tags": {"name": "City Cricket Ground", "sport": "cricket", "leisure": "pitch"}},
            {"type": "way", "id": 102, "center": {"lat": 22.73, "lon": 75.87}, "tags": {"name": "Central Park", "leisure": "park"}},
        ]
    }
    transport = httpx.MockTransport(lambda _req: httpx.Response(200, json=sample_overpass))
    async with httpx.AsyncClient(transport=transport) as client:
        provider = OsmOverpassProvider(client=client)
        found = await provider.discover(22.72, 75.86, 5.0)
    assert len(found) == 1
    assert found[0]["ground_name"] == "City Cricket Ground"
    assert found[0]["access_type"] == "unknown"
    assert found[0]["access_verified"] is False
    assert found[0]["verification_status"] == "pending"


def test_locations_grounds_and_stations_api_integration():
    now = datetime.now(timezone.utc)
    recent_iso = to_utc_iso(now - timedelta(minutes=12))

    ground_items = [
        {
            "ground_id": "grd_1",
            "ground_name": "Indore Gymkhana",
            "city": "Indore",
            "state": "Madhya Pradesh",
            "latitude": Decimal("22.721"),
            "longitude": Decimal("75.860"),
            "geohash": gh_encode(22.721, 75.860, 6),
            "ground_type": "cricket_ground",
            "access_type": "public",
            "access_verified": True,
            "source_type": "manual",
            "verification_status": "verified",
        },
        {
            "ground_id": "grd_2",
            "ground_name": "Holkar Nets",
            "city": "Indore",
            "state": "Madhya Pradesh",
            "latitude": Decimal("22.725"),
            "longitude": Decimal("75.880"),
            "geohash": gh_encode(22.725, 75.880, 6),
            "ground_type": "stadium",
            "access_type": "restricted",
            "access_verified": True,
            "source_type": "manual",
            "verification_status": "verified",
        },
        {
            "ground_id": "grd_rejected",
            "ground_name": "Rejected Field",
            "latitude": Decimal("22.722"),
            "longitude": Decimal("75.861"),
            "geohash": gh_encode(22.722, 75.861, 6),
            "ground_type": "other",
            "access_type": "unknown",
            "access_verified": False,
            "source_type": "osm",
            "verification_status": "rejected",
        },
    ]

    station_items = [
        {"station_id": "st_1", "name": "Regal Square", "city": "Indore", "state": "MP", "lat": Decimal("22.720"), "lon": Decimal("75.865")},
        {"station_id": "st_far", "name": "Distant Station", "city": "Bhopal", "state": "MP", "lat": Decimal("23.259"), "lon": Decimal("77.412")},
    ]
    reading_items = [
        {"station_id": "st_1", "ts_iso": recent_iso, "pm25": Decimal("45"), "pm10": Decimal("80")},
    ]

    app = create_app()

    # Mock Nominatim geocoder
    nom_transport = httpx.MockTransport(
        lambda _req: httpx.Response(
            200,
            json=[{
                "display_name": "Indore, Madhya Pradesh, India",
                "lat": "22.7196",
                "lon": "75.8577",
                "address": {"city": "Indore", "state": "Madhya Pradesh", "country": "India"},
            }],
        )
    )
    loc_client = httpx.AsyncClient(transport=nom_transport)
    app.dependency_overrides[get_location_service] = lambda: LocationService(client=loc_client)
    app.dependency_overrides[get_ground_service] = lambda: GroundService(
        ground_repo=GroundRepository(table=_FakeTable(ground_items))
    )
    app.dependency_overrides[get_station_service] = lambda: StationService(
        station_repo=StationRepository(table=_FakeTable(station_items)),
        aqi_repo=AqiRepository(table=_FakeTable(reading_items)),
    )

    client = TestClient(app)

    # 1. Location search
    loc_resp = client.get("/api/v1/locations/search?q=Indore&limit=5")
    assert loc_resp.status_code == 200
    loc_res = loc_resp.json()["data"]["results"]
    assert len(loc_res) == 1
    assert loc_res[0]["city"] == "Indore"
    assert loc_res[0]["latitude"] == 22.7196

    # 2. Grounds search with pagination (limit=1 -> cursor -> page 2)
    g_page1 = client.get("/api/v1/grounds?latitude=22.7196&longitude=75.8577&radius_km=10&limit=1")
    assert g_page1.status_code == 200
    d1 = g_page1.json()["data"]
    assert len(d1["items"]) == 1
    assert d1["items"][0]["ground_id"] == "grd_1"
    assert d1["next_cursor"] is not None

    g_page2 = client.get(f"/api/v1/grounds?latitude=22.7196&longitude=75.8577&radius_km=10&limit=1&cursor={d1['next_cursor']}")
    assert g_page2.status_code == 200
    d2 = g_page2.json()["data"]
    assert len(d2["items"]) == 1
    assert d2["items"][0]["ground_id"] == "grd_2"
    assert d2["next_cursor"] is None  # rejected ground excluded

    # 3. Invalid coordinates -> 400 INVALID_COORDINATES
    bad_coords = client.get("/api/v1/grounds?latitude=99&longitude=75.85")
    assert bad_coords.status_code == 400
    assert bad_coords.json()["error"]["code"] == "INVALID_COORDINATES"

    # 4. Ground detail (200 & 404)
    assert client.get("/api/v1/grounds/grd_1").status_code == 200
    missing_g = client.get("/api/v1/grounds/grd_missing")
    assert missing_g.status_code == 404
    assert missing_g.json()["error"]["code"] == "GROUND_NOT_FOUND"

    # 5. Nearby stations
    st_resp = client.get("/api/v1/stations/nearby?latitude=22.7196&longitude=75.8577&radius_km=10")
    assert st_resp.status_code == 200
    st_items = st_resp.json()["data"]["items"]
    assert len(st_items) == 1
    assert st_items[0]["station_id"] == "st_1"
    assert st_items[0]["freshness"] == "fresh"
    assert 0.5 < st_items[0]["distance_km"] < 1.5

    # 6. Station detail preserves null pollutants
    st_det = client.get("/api/v1/stations/st_1")
    assert st_det.status_code == 200
    pollutants = st_det.json()["data"]["latest_reading"]["pollutants"]
    assert pollutants["pm25"] == 45.0
    assert pollutants["no2"] is None
    assert client.get("/api/v1/stations/st_unknown").status_code == 404


def test_ground_service_merges_osm_discovery_and_resolves_detail():
    osm_transport = httpx.MockTransport(
        lambda _req: httpx.Response(
            200,
            json={
                "elements": [
                    {
                        "type": "way",
                        "id": 987654,
                        "center": {"lat": 12.9784, "lon": 77.5996},
                        "tags": {
                            "name": "M. Chinnaswamy Stadium",
                            "sport": "cricket",
                            "leisure": "stadium",
                            "addr:city": "Bengaluru",
                            "addr:state": "Karnataka",
                        },
                    }
                ]
            },
        )
    )
    osm_provider = OsmOverpassProvider(client=httpx.AsyncClient(transport=osm_transport))
    app = create_app()
    ground_svc = GroundService(
        ground_repo=GroundRepository(table=_FakeTable([])),
        discovery_provider=osm_provider,
    )
    app.dependency_overrides[get_ground_service] = lambda: ground_svc

    client = TestClient(app)
    resp = client.get("/api/v1/grounds?latitude=12.9716&longitude=77.5946&radius_km=10")
    assert resp.status_code == 200
    items = resp.json()["data"]["items"]
    assert len(items) == 1
    assert items[0]["ground_id"] == "grd_osm_way_987654"
    assert items[0]["ground_name"] == "M. Chinnaswamy Stadium"
    assert items[0]["access_type"] == "unknown"

    detail = client.get("/api/v1/grounds/grd_osm_way_987654")
    assert detail.status_code == 200
    assert detail.json()["data"]["city"] == "Bengaluru"
    assert detail.json()["data"]["source_reference"] == "osm:way/987654"


def test_ground_repository_uses_gsi_query_not_scan_and_paginates():
    from tests.gsi_fakes import forbid_scan

    items = [
        {"ground_id": f"g{i}", "geohash": gh_encode(22.72 + i * 0.0001, 75.86, 6)}
        for i in range(5)
    ] + [{"ground_id": "far", "geohash": gh_encode(28.61, 77.20, 6)}]
    table = _FakeTable(items)
    table.scan = forbid_scan  # any scan fails the test
    repo = GroundRepository(table=table)

    cells = search_cells(22.72, 75.86, 10.0)
    found = {g["ground_id"] for g in repo.list_by_geohash_prefixes_sync(cells)}
    assert found == {f"g{i}" for i in range(5)}  # paginated over >1 page, "far" excluded


def test_ground_repository_sets_geohash_prefix_on_put():
    class _Put:
        def __init__(self):
            self.saved = None

        def put_item(self, Item):
            self.saved = Item

    table = _Put()
    repo = GroundRepository(table=table)
    repo.put_ground_sync({"ground_id": "x", "latitude": 22.72, "longitude": 75.86})
    assert table.saved["geohash"] == gh_encode(22.72, 75.86, 6)
    assert table.saved["geohash_prefix"] == table.saved["geohash"][:4]


@pytest.mark.anyio
async def test_ground_service_reuses_covering_osm_region_cache():
    calls = 0

    def _handler(_req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(
            200,
            json={
                "elements": [
                    {
                        "type": "way",
                        "id": 111,
                        "center": {"lat": 12.9784, "lon": 77.5996},
                        "tags": {"name": "M. Chinnaswamy Stadium", "sport": "cricket", "leisure": "stadium"},
                    }
                ]
            },
        )

    osm_provider = OsmOverpassProvider(client=httpx.AsyncClient(transport=httpx.MockTransport(_handler)))
    svc = GroundService(
        ground_repo=GroundRepository(table=_FakeTable([])),
        discovery_provider=osm_provider,
    )

    first = await svc.search_grounds(latitude=12.9716, longitude=77.5946, radius_km=15.0)
    assert len(first.items) == 1
    assert calls == 1

    # Shifted pin inside the already-cached 15 km circle should hit cache with 0 extra provider calls
    second = await svc.search_grounds(latitude=12.985, longitude=77.605, radius_km=5.0)
    assert len(second.items) == 1
    assert calls == 1

    # Radius exceeding cached coverage triggers a fresh fetch
    third = await svc.search_grounds(latitude=12.985, longitude=77.605, radius_km=25.0)
    assert len(third.items) == 1
    assert calls == 2
