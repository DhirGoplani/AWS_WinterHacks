"""Repository for `aqi_stations` DynamoDB table (Section 4.1)."""
from __future__ import annotations

import threading
import time
from typing import Any

from app.core.config import Settings, get_settings
from app.repositories.dynamodb import decimal_to_native, get_dynamodb_resource, run_ddb


def _normalize_station(raw: dict[str, Any]) -> dict[str, Any]:
    """Normalize `lat`/`lon` from collector schema into `latitude`/`longitude`."""
    item = decimal_to_native(raw)
    lat = item.get("latitude", item.get("lat"))
    lon = item.get("longitude", item.get("lon"))
    return {
        "station_id": item.get("station_id"),
        "name": item.get("name") or item.get("station_id"),
        "city": item.get("city"),
        "state": item.get("state"),
        "latitude": float(lat) if lat is not None else None,
        "longitude": float(lon) if lon is not None else None,
    }


class StationRepository:
    """Data access layer for AQI monitoring station metadata."""

    def __init__(
        self,
        settings: Settings | None = None,
        table: Any = None,
        cache_ttl_seconds: int = 900,
    ) -> None:
        self.settings = settings or get_settings()
        self._table = table
        self._cache_ttl_seconds = cache_ttl_seconds
        self._cached_stations: list[dict[str, Any]] | None = None
        self._cached_by_id: dict[str, dict[str, Any]] = {}
        self._cached_at: float = 0.0
        self._cache_lock = threading.Lock()

    def _get_table(self):
        if self._table is not None:
            return self._table
        ddb = get_dynamodb_resource(self.settings.aws_region)
        return ddb.Table(self.settings.aqi_stations_table)

    def get_by_id_sync(self, station_id: str) -> dict[str, Any] | None:
        now = time.monotonic()
        if self._cached_stations is not None and (now - self._cached_at) < self._cache_ttl_seconds:
            cached = self._cached_by_id.get(station_id)
            if cached is not None:
                return dict(cached)
        table = self._get_table()
        resp = table.get_item(Key={"station_id": station_id})
        item = resp.get("Item")
        return _normalize_station(item) if item else None

    async def get_by_id(self, station_id: str) -> dict[str, Any] | None:
        return await run_ddb(self.get_by_id_sync, station_id)

    def list_all_sync(self) -> list[dict[str, Any]]:
        now = time.monotonic()
        if self._cached_stations is not None and (now - self._cached_at) < self._cache_ttl_seconds:
            return list(self._cached_stations)

        with self._cache_lock:
            now = time.monotonic()
            if self._cached_stations is not None and (now - self._cached_at) < self._cache_ttl_seconds:
                return list(self._cached_stations)

            table = self._get_table()
            items: list[dict[str, Any]] = []
            resp = table.scan()
            items.extend(_normalize_station(r) for r in resp.get("Items", []))
            while "LastEvaluatedKey" in resp:
                resp = table.scan(ExclusiveStartKey=resp["LastEvaluatedKey"])
                items.extend(_normalize_station(r) for r in resp.get("Items", []))

            self._cached_stations = items
            self._cached_by_id = {str(s["station_id"]): s for s in items if s.get("station_id")}
            self._cached_at = time.monotonic()
            return list(items)

    async def list_all(self) -> list[dict[str, Any]]:
        return await run_ddb(self.list_all_sync)
