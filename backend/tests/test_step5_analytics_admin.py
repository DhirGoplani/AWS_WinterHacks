"""Step 5 tests: station history, analytics, and protected admin ground endpoints."""
from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi.testclient import TestClient

from app.api.v1.admin import AdminGroundService, get_admin_ground_service
from app.api.v1.analytics import get_analytics_service
from app.api.v1.stations import get_station_service
from app.core.config import Settings
from app.core.dependencies import get_app_settings
from app.main import create_app
from app.repositories.aqi import AqiRepository
from app.repositories.ground import GroundRepository
from tests.gsi_fakes import forbid_scan, query_grounds_index
from app.repositories.mapping import GroundStationMappingRepository
from app.repositories.station import StationRepository
from app.services.analytics import AnalyticsService
from app.services.station import StationService
from app.utils.datetime_utils import to_utc_iso


class _FakeStationTable:
    def __init__(self, items: list[dict]) -> None:
        self._items = items

    def get_item(self, Key: dict):
        for item in self._items:
            if item.get("station_id") == Key.get("station_id"):
                return {"Item": item}
        return {}

    def scan(self, **_kwargs):
        return {"Items": list(self._items)}


class _FakeAqiTable:
    def __init__(self, rows_by_station: dict[str, list[dict]]) -> None:
        self._rows = rows_by_station

    def query(self, **kwargs):
        cond = kwargs["KeyConditionExpression"]
        # Handle both Key("station_id").eq(s) and Key("station_id").eq(s) & Key("ts_iso").between(a, b)
        station_id = cond._values[0]._values[1] if hasattr(cond._values[0], "_values") else cond._values[1]
        rows = list(self._rows.get(station_id, []))
        if not kwargs.get("ScanIndexForward", True):
            rows.sort(key=lambda r: r["ts_iso"], reverse=True)
        else:
            rows.sort(key=lambda r: r["ts_iso"])

        start = int(kwargs.get("ExclusiveStartKey", {}).get("idx", 0))
        limit = int(kwargs.get("Limit", 100))
        page = rows[start : start + limit]
        resp: dict = {"Items": page}
        if start + limit < len(rows):
            resp["LastEvaluatedKey"] = {"idx": start + limit}
        return resp


class _FakeGroundTable:
    def __init__(self) -> None:
        self.items: dict[str, dict] = {
            "grd_pending_1": {
                "ground_id": "grd_pending_1",
                "ground_name": "OSM Candidate Field",
                "latitude": Decimal("22.72"),
                "longitude": Decimal("75.86"),
                "geohash": "tgd6b0",
                "ground_type": "cricket_ground",
                "access_type": "unknown",
                "access_verified": False,
                "source_type": "osm",
                "verification_status": "pending",
            }
        }

    def get_item(self, Key: dict):
        item = self.items.get(Key["ground_id"])
        return {"Item": item} if item else {}

    scan = staticmethod(forbid_scan)

    def query(self, **kwargs):
        return query_grounds_index(list(self.items.values()), **kwargs)

    def put_item(self, Item: dict):
        self.items[Item["ground_id"]] = Item

    def update_item(self, Key: dict, ExpressionAttributeNames: dict, ExpressionAttributeValues: dict, **_kwargs):
        gid = Key["ground_id"]
        if gid not in self.items:
            from botocore.exceptions import ClientError

            raise ClientError({"Error": {"Code": "ConditionalCheckFailedException"}}, "UpdateItem")
        item = dict(self.items[gid])
        for name_key, field in ExpressionAttributeNames.items():
            val_key = name_key.replace("#f", ":v")
            item[field] = ExpressionAttributeValues[val_key]
        self.items[gid] = item
        return {"Attributes": item}


class _FakeMappingTable:
    def __init__(self) -> None:
        self.written: list[dict] = []

    @contextmanager
    def batch_writer(self):
        class _Batch:
            def __init__(self, target: list[dict]) -> None:
                self._target = target

            def put_item(self, Item: dict):
                self._target.append(Item)

        yield _Batch(self.written)


def _setup_client(admin_key: str = "top-secret-admin") -> tuple[TestClient, _FakeGroundTable, _FakeMappingTable]:
    now = datetime.now(timezone.utc)
    t1 = to_utc_iso(now - timedelta(hours=3))
    t2 = to_utc_iso(now - timedelta(hours=1))
    t3 = to_utc_iso(now - timedelta(minutes=15))

    stations = [
        {"station_id": "st_fresh", "name": "Fresh St", "city": "Indore", "state": "MP", "lat": Decimal("22.72"), "lon": Decimal("75.86")},
        {"station_id": "st_empty", "name": "Empty St", "city": "Indore", "state": "MP", "lat": Decimal("22.75"), "lon": Decimal("75.90")},
    ]
    rows = {
        "st_fresh": [
            {"station_id": "st_fresh", "ts_iso": t1, "pm25": Decimal("30"), "pm10": Decimal("60"), "no2": Decimal("20")},
            {"station_id": "st_fresh", "ts_iso": t2, "pm25": Decimal("45"), "pm10": Decimal("80"), "no2": Decimal("25")},
            {"station_id": "st_fresh", "ts_iso": t3, "pm25": Decimal("50"), "pm10": Decimal("85"), "no2": Decimal("30")},
        ]
    }

    station_repo = StationRepository(table=_FakeStationTable(stations))
    aqi_repo = AqiRepository(table=_FakeAqiTable(rows))
    ground_table = _FakeGroundTable()
    mapping_table = _FakeMappingTable()
    ground_repo = GroundRepository(table=ground_table)
    mapping_repo = GroundStationMappingRepository(table=mapping_table)

    settings = Settings(admin_api_key=admin_key)
    app = create_app()
    app.dependency_overrides[get_app_settings] = lambda: settings
    app.dependency_overrides[get_station_service] = lambda: StationService(station_repo=station_repo, aqi_repo=aqi_repo, settings=settings)
    app.dependency_overrides[get_analytics_service] = lambda: AnalyticsService(station_repo=station_repo, aqi_repo=aqi_repo, settings=settings)
    app.dependency_overrides[get_admin_ground_service] = lambda: AdminGroundService(
        ground_repo=ground_repo,
        station_repo=station_repo,
        mapping_repo=mapping_repo,
        settings=settings,
    )
    return TestClient(app), ground_table, mapping_table


def test_station_history_and_analytics_endpoints():
    client, _, _ = _setup_client()

    # History pagination (limit=2 -> page 2)
    h1 = client.get("/api/v1/stations/st_fresh/history?limit=2")
    assert h1.status_code == 200
    d1 = h1.json()["data"]
    assert len(d1["items"]) == 2
    assert d1["next_cursor"] is not None
    assert d1["items"][0]["observed_at"] < d1["items"][1]["observed_at"]

    h2 = client.get(f"/api/v1/stations/st_fresh/history?limit=2&cursor={d1['next_cursor']}")
    assert h2.status_code == 200
    assert len(h2.json()["data"]["items"]) == 1
    assert h2.json()["data"]["next_cursor"] is None

    # Invalid range (>7 days)
    bad_from = to_utc_iso(datetime.now(timezone.utc) - timedelta(days=10))
    assert client.get(f"/api/v1/stations/st_fresh/history?from={bad_from}").status_code == 400
    assert client.get("/api/v1/stations/st_unknown/history").status_code == 404

    # Hourly analytics (no interpolation)
    hourly = client.get(f"/api/v1/analytics/aqi/hourly?station_id=st_fresh&from={bad_from}")
    assert hourly.status_code == 200
    hd = hourly.json()["data"]
    assert hd["interpolated"] is False
    assert len(hd["items"]) >= 2
    assert any("7-day" in w for w in hd["warnings"])

    # Trends
    trends = client.get("/api/v1/analytics/aqi/trends?station_id=st_fresh")
    assert trends.status_code == 200
    td = trends.json()["data"]
    assert td["observation_count"] == 3
    assert td["aqi_min"] is not None and td["aqi_max"] is not None
    assert "not forecasts" in td["note"].lower()

    # Coverage
    cov = client.get("/api/v1/analytics/coverage")
    assert cov.status_code == 200
    cd = cov.json()["data"]
    assert cd["total_stations"] == 2
    assert cd["fresh_count"] == 1
    assert cd["missing_or_unknown_count"] == 1


def test_admin_auth_and_ground_crud_workflow():
    client, _gt, mapping_table = _setup_client(admin_key="top-secret-admin")

    # Reject missing / wrong admin key
    assert client.get("/api/v1/admin/grounds/pending").status_code == 401
    assert client.get("/api/v1/admin/grounds/pending", headers={"X-Admin-Key": "bad"}).status_code == 401

    # Unconfigured admin key -> 403
    client_no_key, _, _ = _setup_client(admin_key="")
    assert client_no_key.get("/api/v1/admin/grounds/pending", headers={"X-Admin-Key": "anything"}).status_code == 403

    headers = {"X-Admin-Key": "top-secret-admin"}

    # Pending list
    pend = client.get("/api/v1/admin/grounds/pending", headers=headers)
    assert pend.status_code == 200
    assert len(pend.json()["data"]) == 1

    # Create ground (201 + computes station mappings)
    created = client.post(
        "/api/v1/admin/grounds",
        headers=headers,
        json={
            "ground_name": "Verified Indore Pitch",
            "city": "Indore",
            "state": "Madhya Pradesh",
            "latitude": 22.721,
            "longitude": 75.861,
            "ground_type": "cricket_ground",
            "access_type": "public",
            "access_verified": True,
            "verification_status": "verified",
        },
    )
    assert created.status_code == 201
    c_data = created.json()["data"]
    assert c_data["ground_name"] == "Verified Indore Pitch"
    assert c_data["geohash"] is not None
    assert len(mapping_table.written) == 2  # both Indore stations within 10km mapped

    # Verify/update pending ground -> 200, missing -> 404
    patched = client.patch(
        "/api/v1/admin/grounds/grd_pending_1",
        headers=headers,
        json={"verification_status": "verified", "access_type": "public", "access_verified": True},
    )
    assert patched.status_code == 200
    assert patched.json()["data"]["verification_status"] == "verified"
    assert patched.json()["data"]["access_verified"] is True

    assert client.patch("/api/v1/admin/grounds/grd_nope", headers=headers, json={"verification_status": "rejected"}).status_code == 404
