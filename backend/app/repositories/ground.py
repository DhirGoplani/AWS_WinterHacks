"""Repository for the `grounds` DynamoDB table (Section 4.2).

Spatial search and the admin pending queue are served by GSIs, never by table scans:

* ``geohash-index``              PK ``geohash_prefix`` (4 chars), SK ``geohash`` (6 chars)
* ``verification-status-index``  PK ``verification_status``, SK ``created_at``

``geohash_prefix`` is a derived attribute. It is set centrally in ``put_ground_sync`` so
every writer (admin API, OSM discovery, seed script) gets it automatically.
"""
from __future__ import annotations

import asyncio
import time
from typing import Any

from boto3.dynamodb.conditions import Key
from botocore.exceptions import ClientError

from app.core.config import Settings, get_settings
from app.repositories.dynamodb import decimal_to_native, get_dynamodb_resource, native_to_decimal, run_ddb
from app.utils.geohash import cell_key_parts, encode as geohash_encode, partition_prefix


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
        # geohash cell -> (monotonic timestamp, items)
        self._cell_cache: dict[str, tuple[float, list[dict[str, Any]]]] = {}

    def _get_table(self):
        if self._table is not None:
            return self._table
        ddb = get_dynamodb_resource(self.settings.aws_region)
        return ddb.Table(self.settings.grounds_table)

    def invalidate_cache(self) -> None:
        self._cell_cache.clear()

    def _query_all_sync(self, **kwargs: Any) -> list[dict[str, Any]]:
        """Run a Query and follow LastEvaluatedKey until exhausted."""
        table = self._get_table()
        items: list[dict[str, Any]] = []
        while True:
            resp = table.query(**kwargs)
            items.extend(decimal_to_native(resp.get("Items", [])))
            last_key = resp.get("LastEvaluatedKey")
            if not last_key:
                return items
            kwargs["ExclusiveStartKey"] = last_key

    def get_by_id_sync(self, ground_id: str) -> dict[str, Any] | None:
        table = self._get_table()
        resp = table.get_item(Key={"ground_id": ground_id})
        item = resp.get("Item")
        return decimal_to_native(item) if item else None

    async def get_by_id(self, ground_id: str) -> dict[str, Any] | None:
        return await run_ddb(self.get_by_id_sync, ground_id)

    def _list_cell_sync(self, cell: str) -> list[dict[str, Any]]:
        """Query one geohash cell through the geohash GSI (short per-cell cache)."""
        now = time.monotonic()
        cached = self._cell_cache.get(cell)
        if cached is not None and (now - cached[0]) < self._cache_ttl_seconds:
            return list(cached[1])

        pk, sk_prefix = cell_key_parts(cell)
        condition = Key("geohash_prefix").eq(pk)
        if sk_prefix is not None:
            condition = condition & Key("geohash").begins_with(sk_prefix)
        items = self._query_all_sync(
            IndexName=self.settings.grounds_geohash_index,
            KeyConditionExpression=condition,
        )
        self._cell_cache[cell] = (time.monotonic(), items)
        return list(items)

    @staticmethod
    def _dedupe(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        seen: set[str] = set()
        out: list[dict[str, Any]] = []
        for item in items:
            gid = str(item.get("ground_id") or "")
            if gid and gid in seen:
                continue
            seen.add(gid)
            out.append(item)
        return out

    def list_by_geohash_prefixes_sync(self, prefixes: list[str]) -> list[dict[str, Any]]:
        """Return grounds in the given geohash cells (>= 4 chars each), via the GSI."""
        results: list[dict[str, Any]] = []
        for cell in prefixes:
            results.extend(self._list_cell_sync(cell))
        return self._dedupe(results)

    async def list_by_geohash_prefixes(self, prefixes: list[str]) -> list[dict[str, Any]]:
        per_cell = await asyncio.gather(*(run_ddb(self._list_cell_sync, cell) for cell in prefixes))
        return self._dedupe([item for cell_items in per_cell for item in cell_items])

    def list_pending_sync(self) -> list[dict[str, Any]]:
        return self._query_all_sync(
            IndexName=self.settings.grounds_status_index,
            KeyConditionExpression=Key("verification_status").eq("pending"),
        )

    async def list_pending(self) -> list[dict[str, Any]]:
        return await run_ddb(self.list_pending_sync)

    @staticmethod
    def _with_geohash_prefix(item: dict[str, Any]) -> dict[str, Any]:
        """Return a copy of the item with the derived GSI partition attribute set."""
        out = dict(item)
        gh = out.get("geohash")
        if not gh and out.get("latitude") is not None and out.get("longitude") is not None:
            gh = geohash_encode(float(out["latitude"]), float(out["longitude"]), precision=6)
            out["geohash"] = gh
        if gh:
            out["geohash_prefix"] = partition_prefix(str(gh))
        return out

    def put_ground_sync(self, item: dict[str, Any], *, invalidate: bool = True) -> dict[str, Any]:
        table = self._get_table()
        ddb_item = native_to_decimal(self._with_geohash_prefix(item))
        table.put_item(Item=ddb_item)
        if invalidate:
            self.invalidate_cache()
        return decimal_to_native(ddb_item)

    async def put_ground(self, item: dict[str, Any], *, invalidate: bool = True) -> dict[str, Any]:
        return await run_ddb(self.put_ground_sync, item, invalidate=invalidate)

    def update_ground_sync(self, ground_id: str, updates: dict[str, Any]) -> dict[str, Any] | None:
        clean = {k: v for k, v in updates.items() if v is not None}
        # geohash_prefix is derived; never let callers set it independently of geohash.
        clean.pop("geohash_prefix", None)
        if clean.get("geohash"):
            clean["geohash_prefix"] = partition_prefix(str(clean["geohash"]))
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