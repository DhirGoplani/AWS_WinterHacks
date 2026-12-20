"""Repository for `ground_station_mapping` DynamoDB table (Section 4.3)."""
from __future__ import annotations

import asyncio
import time
from typing import Any

from boto3.dynamodb.conditions import Key

from app.core.config import Settings, get_settings
from app.repositories.dynamodb import decimal_to_native, get_dynamodb_resource, native_to_decimal, run_ddb


class GroundStationMappingRepository:
    """Manage precomputed geographic relationships between grounds and AQI stations."""

    def __init__(
        self,
        settings: Settings | None = None,
        table: Any = None,
        cache_ttl_seconds: int = 300,
    ) -> None:
        self.settings = settings or get_settings()
        self._table = table
        self._cache_ttl_seconds = cache_ttl_seconds
        self._cache: dict[str, tuple[float, list[dict[str, Any]]]] = {}
        self._inflight: dict[str, asyncio.Task[list[dict[str, Any]]]] = {}

    def _get_table(self):
        if self._table is not None:
            return self._table
        ddb = get_dynamodb_resource(self.settings.aws_region)
        return ddb.Table(self.settings.ground_station_mapping_table)

    def get_for_ground_sync(self, ground_id: str) -> list[dict[str, Any]]:
        table = self._get_table()
        items: list[dict[str, Any]] = []
        resp = table.query(KeyConditionExpression=Key("ground_id").eq(ground_id))
        items.extend(decimal_to_native(resp.get("Items", [])))
        while "LastEvaluatedKey" in resp:
            resp = table.query(
                KeyConditionExpression=Key("ground_id").eq(ground_id),
                ExclusiveStartKey=resp["LastEvaluatedKey"],
            )
            items.extend(decimal_to_native(resp.get("Items", [])))
        items.sort(key=lambda row: float(row.get("distance_km", 9999.0)))
        return items

    async def get_for_ground(self, ground_id: str) -> list[dict[str, Any]]:
        if self._cache_ttl_seconds > 0:
            cached = self._cache.get(ground_id)
            if cached is not None and (time.monotonic() - cached[0]) < self._cache_ttl_seconds:
                return [dict(row) for row in cached[1]]

        task = self._inflight.get(ground_id)
        if task is None:
            task = asyncio.create_task(run_ddb(self.get_for_ground_sync, ground_id))
            self._inflight[ground_id] = task
        try:
            items = await task
            if self._cache_ttl_seconds > 0:
                self._cache[ground_id] = (time.monotonic(), list(items))
            return [dict(row) for row in items]
        finally:
            if self._inflight.get(ground_id) is task:
                self._inflight.pop(ground_id, None)

    def put_mappings_sync(self, mappings: list[dict[str, Any]]) -> None:
        if not mappings:
            return
        table = self._get_table()
        with table.batch_writer() as batch:
            for row in mappings:
                batch.put_item(Item=native_to_decimal(row))
                gid = str(row.get("ground_id") or "")
                if gid:
                    self._cache.pop(gid, None)

    async def put_mappings(self, mappings: list[dict[str, Any]]) -> None:
        await run_ddb(self.put_mappings_sync, mappings)
