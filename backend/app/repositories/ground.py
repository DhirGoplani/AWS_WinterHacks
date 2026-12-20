"""Repository for the `grounds` DynamoDB table (Section 4.2)."""
from __future__ import annotations

import threading
import time
from typing import Any

from boto3.dynamodb.conditions import Attr
from botocore.exceptions import ClientError

from app.core.config import Settings, get_settings
from app.repositories.dynamodb import decimal_to_native, get_dynamodb_resource, native_to_decimal, run_ddb


class GroundRepository:
    """Data access layer for cricket grounds in DynamoDB."""

    def __init__(
        self,
        settings: Settings | None = None,
        table: Any = None,
        cache_ttl_seconds: int = 120,
    ) -> None:
        self.settings = settings or get_settings()
        self._table = table
        self._cache_ttl_seconds = cache_ttl_seconds
        self._cached_all: list[dict[str, Any]] | None = None
        self._cached_at: float = 0.0
        self._cache_lock = threading.Lock()

    def _get_table(self):
        if self._table is not None:
            return self._table
        ddb = get_dynamodb_resource(self.settings.aws_region)
        return ddb.Table(self.settings.grounds_table)

    def invalidate_cache(self) -> None:
        self._cached_all = None
        self._cached_at = 0.0

    def _scan_all_sync(self) -> list[dict[str, Any]]:
        table = self._get_table()
        items: list[dict[str, Any]] = []
        resp = table.scan()
        items.extend(decimal_to_native(resp.get("Items", [])))
        while "LastEvaluatedKey" in resp:
            resp = table.scan(ExclusiveStartKey=resp["LastEvaluatedKey"])
            items.extend(decimal_to_native(resp.get("Items", [])))
        return items

    def _get_all_cached_sync(self) -> list[dict[str, Any]]:
        now = time.monotonic()
        if self._cached_all is not None and (now - self._cached_at) < self._cache_ttl_seconds:
            return list(self._cached_all)
        with self._cache_lock:
            now = time.monotonic()
            if self._cached_all is not None and (now - self._cached_at) < self._cache_ttl_seconds:
                return list(self._cached_all)
            items = self._scan_all_sync()
            self._cached_all = items
            self._cached_at = time.monotonic()
            return list(items)

    def get_by_id_sync(self, ground_id: str) -> dict[str, Any] | None:
        table = self._get_table()
        resp = table.get_item(Key={"ground_id": ground_id})
        item = resp.get("Item")
        return decimal_to_native(item) if item else None

    async def get_by_id(self, ground_id: str) -> dict[str, Any] | None:
        return await run_ddb(self.get_by_id_sync, ground_id)

    def list_by_geohash_prefixes_sync(self, prefixes: list[str]) -> list[dict[str, Any]]:
        """Return grounds whose geohash starts with any of the candidate cells."""
        all_grounds = self._get_all_cached_sync()
        prefix_tuple = tuple(prefixes)
        return [
            item
            for item in all_grounds
            if str(item.get("geohash") or "").startswith(prefix_tuple)
        ]

    async def list_by_geohash_prefixes(self, prefixes: list[str]) -> list[dict[str, Any]]:
        return await run_ddb(self.list_by_geohash_prefixes_sync, prefixes)

    def list_pending_sync(self) -> list[dict[str, Any]]:
        table = self._get_table()
        items: list[dict[str, Any]] = []
        resp = table.scan(FilterExpression=Attr("verification_status").eq("pending"))
        items.extend(decimal_to_native(resp.get("Items", [])))
        while "LastEvaluatedKey" in resp:
            resp = table.scan(
                FilterExpression=Attr("verification_status").eq("pending"),
                ExclusiveStartKey=resp["LastEvaluatedKey"],
            )
            items.extend(decimal_to_native(resp.get("Items", [])))
        return items

    async def list_pending(self) -> list[dict[str, Any]]:
        return await run_ddb(self.list_pending_sync)

    def put_ground_sync(self, item: dict[str, Any], *, invalidate: bool = True) -> dict[str, Any]:
        table = self._get_table()
        ddb_item = native_to_decimal(item)
        table.put_item(Item=ddb_item)
        if invalidate:
            self.invalidate_cache()
        return decimal_to_native(ddb_item)

    async def put_ground(self, item: dict[str, Any], *, invalidate: bool = True) -> dict[str, Any]:
        return await run_ddb(self.put_ground_sync, item, invalidate=invalidate)

    def update_ground_sync(self, ground_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        clean = {k: v for k, v in updates.items() if v is not None}
        if not clean:
            return self.get_by_id_sync(ground_id)
        table = self._get_table()
        expr_names: dict[str, str] = {}
        expr_values: dict[str, Any] = {}
        clauses: list[str] = []
        for idx, (field, value) in enumerate(clean.items()):
            name_key = f"#f{idx}"
            val_key = f":v{idx}"
            expr_names[name_key] = field
            expr_values[val_key] = native_to_decimal(value)
            clauses.append(f"{name_key} = {val_key}")
        try:
            resp = table.update_item(
                Key={"ground_id": ground_id},
                UpdateExpression="SET " + ", ".join(clauses),
                ExpressionAttributeNames=expr_names,
                ExpressionAttributeValues=expr_values,
                ConditionExpression="attribute_exists(ground_id)",
                ReturnValues="ALL_NEW",
            )
        except ClientError as exc:
            if exc.response["Error"]["Code"] == "ConditionalCheckFailedException":
                return None
            raise
        self.invalidate_cache()
        attrs = resp.get("Attributes")
        return decimal_to_native(attrs) if attrs else None

    async def update_ground(self, ground_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        return await run_ddb(self.update_ground_sync, ground_id, updates)
