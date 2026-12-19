"""Step 1 tests: foundation, envelopes, Decimal conversion, timestamps, and health endpoints."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from fastapi import Depends
from fastapi.testclient import TestClient

from app.api.v1.health import get_health_checker
from app.core.config import Settings
from app.core.dependencies import get_app_settings, require_admin_key
from app.core.exceptions import AppError
from app.main import create_app
from app.repositories.dynamodb import decimal_to_native, native_to_decimal
from app.utils.datetime_utils import compute_reading_age_minutes, parse_iso_utc, to_utc_iso


class _FakeHealthChecker:
    def __init__(self, result: dict[str, str]) -> None:
        self._result = result

    async def check_tables(self) -> dict[str, str]:
        return self._result


def test_decimal_conversion_roundtrip():
    raw = {
        "pm25": Decimal("45.5"),
        "aqi": Decimal("92"),
        "nested": [{"lat": Decimal("22.7196"), "flag": True, "missing": None}],
    }
    native = decimal_to_native(raw)
    assert native == {
        "pm25": 45.5,
        "aqi": 92,
        "nested": [{"lat": 22.7196, "flag": True, "missing": None}],
    }
    assert isinstance(native["aqi"], int)
    assert isinstance(native["pm25"], float)

    back = native_to_decimal({"lat": 22.7196, "empty": None, "ok": False})
    assert back == {"lat": Decimal("22.7196"), "ok": False}


def test_datetime_parsing_and_reading_age():
    dt = parse_iso_utc("2026-12-19T10:15:00+05:30")
    assert dt == datetime(2026, 12, 19, 4, 45, 0, tzinfo=timezone.utc)
    assert to_utc_iso(dt) == "2026-12-19T04:45:00Z"

    now = datetime(2026, 12, 19, 5, 0, 0, tzinfo=timezone.utc)
    age, malformed, future = compute_reading_age_minutes("2026-12-19T04:45:00Z", now=now)
    assert age == 15.0
    assert malformed is False
    assert future is False

    # Malformed / missing
    assert compute_reading_age_minutes(None, now=now) == (None, True, False)
    assert compute_reading_age_minutes("not-a-timestamp", now=now) == (None, True, False)

    # Future skew (> 120s)
    future_ts = to_utc_iso(now + timedelta(minutes=10))
    assert compute_reading_age_minutes(future_ts, now=now) == (None, False, True)

    # Minor clock skew (<= 120s) clamped to 0.0
    slight_future = to_utc_iso(now + timedelta(seconds=30))
    assert compute_reading_age_minutes(slight_future, now=now) == (0.0, False, False)


def test_health_endpoint_envelope():
    app = create_app()
    client = TestClient(app)

    resp = client.get("/api/v1/health", headers={"X-Request-ID": "req-123"})
    assert resp.status_code == 200
    assert resp.headers["X-Request-ID"] == "req-123"
    body = resp.json()
    assert body["data"] == {"status": "ok", "service": "clearplay-api", "version": "1.0.0"}
    assert body["meta"]["request_id"] == "req-123"
    assert body["meta"]["generated_at"].endswith("Z")


def test_dependencies_health_ok_and_unavailable():
    app = create_app()
    app.dependency_overrides[get_health_checker] = lambda: _FakeHealthChecker({"status": "ok"})
    client = TestClient(app)

    resp = client.get("/api/v1/health/dependencies")
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["dynamodb"]["status"] == "ok"
    assert data["aqi_data"]["status"] == "ok"
    assert data["weather_provider"]["status"] == "ok"

    app.dependency_overrides[get_health_checker] = lambda: _FakeHealthChecker(
        {"status": "unavailable", "message": "DynamoDB check failed (ResourceNotFoundException)"}
    )
    resp2 = client.get("/api/v1/health/dependencies")
    assert resp2.status_code == 200
    data2 = resp2.json()["data"]
    assert data2["dynamodb"]["status"] == "unavailable"
    assert data2["aqi_data"]["status"] == "unavailable"


def test_error_envelope_and_admin_guard():
    app = create_app()
    app.dependency_overrides[get_app_settings] = lambda: Settings(admin_api_key="secret-admin-key")

    @app.get("/api/v1/_test-error")
    async def _err():
        raise AppError(
            code="INVALID_COORDINATES",
            message="Latitude must be between -90 and 90.",
            status_code=400,
        )

    @app.get("/api/v1/_test-admin", dependencies=[Depends(require_admin_key)])
    async def _admin():
        return {"ok": True}

    client = TestClient(app)

    err_resp = client.get("/api/v1/_test-error")
    assert err_resp.status_code == 400
    err = err_resp.json()["error"]
    assert err["code"] == "INVALID_COORDINATES"
    assert err["message"] == "Latitude must be between -90 and 90."
    assert err["request_id"]

    # Admin checks
    assert client.get("/api/v1/_test-admin").status_code == 401
    assert client.get("/api/v1/_test-admin", headers={"X-Admin-Key": "wrong"}).status_code == 401
    assert client.get("/api/v1/_test-admin", headers={"X-Admin-Key": "secret-admin-key"}).status_code == 200
