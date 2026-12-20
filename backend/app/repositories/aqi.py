"""Repository for `aqi_readings` DynamoDB table with TTL enforcement (Section 4.1 & 4.6)."""
from __future__ import annotations

import asyncio
import time
from typing import Any

from boto3.dynamodb.conditions import Key

from app.core.config import Settings, get_settings
from app.repositories.dynamodb import decimal_to_native, get_dynamodb_resource, run_ddb


def is_not_expired(item: dict[str, Any], now_epoch: int | None = None) -> bool:
    """Enforce strict TTL exclusion at read time (Section 4.6 & Appendix B)."""
    ttl = item.get("ttl")
    if ttl is None:
        return True
    current = now_epoch if now_epoch is not None else int(time.time())
    try:
        return int(ttl) > current
    except (TypeError, ValueError):
        return True


class AqiRepository:
    """Data access layer for time-series station pollutant readings."""

    def __init__(
        self,
        settings: Settings | None = None,
        table: Any = None,
        latest_cache_ttl_seconds: int = 60,
    ) -> None:
        self.settings = settings or get_settings()
        self._table = table
        self._latest_cache_ttl_seconds = latest_cache_ttl_seconds
        self._latest_cache: dict[str, tuple[float, dict[str, Any] | None]] = {}
        self._inflight_latest: dict[str, asyncio.Task[dict[str, Any] | None]] = {}

    def _get_table(self):
        if self._table is not None:
            return self._table
        ddb = get_dynamodb_resource(self.settings.aws_region)
        return ddb.Table(self.settings.aqi_readings_table)

    def get_latest_for_station_sync(
        self, station_id: str, now_epoch: int | None = None
    ) -> dict[str, Any] | None:
        """Fetch newest non-expired observation for a station."""
        if now_epoch is None and self._latest_cache_ttl_seconds > 0:
            cached = self._latest_cache.get(station_id)
            if cached is not None and (time.monotonic() - cached[0]) < self._latest_cache_ttl_seconds:
                return dict(cached[1]) if cached[1] is not None else None

        table = self._get_table()
        resp = table.query(
            KeyConditionExpression=Key("station_id").eq(station_id),
            ScanIndexForward=False,
            Limit=10,
        )
        result: dict[str, Any] | None = None
        for raw in resp.get("Items", []):
            item = decimal_to_native(raw)
            if is_not_expired(item, now_epoch=now_epoch):
                result = item
                break

        if now_epoch is None and self._latest_cache_ttl_seconds > 0:
            self._latest_cache[station_id] = (time.monotonic(), result)
        return dict(result) if result is not None else None

    async def get_latest_for_station(
        self, station_id: str, now_epoch: int | None = None
    ) -> dict[str, Any] | None:
        if now_epoch is not None:
            return await run_ddb(self.get_latest_for_station_sync, station_id, now_epoch)

        if self._latest_cache_ttl_seconds > 0:
            cached = self._latest_cache.get(station_id)
            if cached is not None and (time.monotonic() - cached[0]) < self._latest_cache_ttl_seconds:
                return dict(cached[1]) if cached[1] is not None else None

        task = self._inflight_latest.get(station_id)
        if task is None:
            task = asyncio.create_task(run_ddb(self.get_latest_for_station_sync, station_id, None))
            self._inflight_latest[station_id] = task
        try:
            res = await task
            return dict(res) if res is not None else None
        finally:
            if self._inflight_latest.get(station_id) is task:
                self._inflight_latest.pop(station_id, None)

    def get_history_sync(
        self,
        station_id: str,
        from_iso: str,
        to_iso: str,
        *,
        limit: int = 100,
        exclusive_start_key: dict[str, Any] | None = None,
        now_epoch: int | None = None,
    ) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
        """Fetch chronological non-expired station readings within a bounded window."""
        table = self._get_table()
        kwargs: dict[str, Any] = {
            "KeyConditionExpression": (
                Key("station_id").eq(station_id) & Key("ts_iso").between(from_iso, to_iso)
            ),
            "ScanIndexForward": True,
            "Limit": limit,
        }
        if exclusive_start_key:
            kwargs["ExclusiveStartKey"] = exclusive_start_key
        resp = table.query(**kwargs)
        items = [
            decimal_to_native(raw)
            for raw in resp.get("Items", [])
            if is_not_expired(decimal_to_native(raw), now_epoch=now_epoch)
        ]
        return items, resp.get("LastEvaluatedKey")

    async def get_history(
        self,
        station_id: str,
        from_iso: str,
        to_iso: str,
        *,
        limit: int = 100,
        exclusive_start_key: dict[str, Any] | None = None,
        now_epoch: int | None = None,
    ) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
        return await run_ddb(
            self.get_history_sync,
            station_id,
            from_iso,
            to_iso,
            limit=limit,
            exclusive_start_key=exclusive_start_key,
            now_epoch=now_epoch,
        )
