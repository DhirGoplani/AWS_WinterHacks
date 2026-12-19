"""Repository for `ground_station_mapping` DynamoDB table (Section 4.3)."""
from __future__ import annotations

from typing import Any

from boto3.dynamodb.conditions import Key

from app.core.config import Settings, get_settings
from app.repositories.dynamodb import decimal_to_native, get_dynamodb_resource, native_to_decimal, run_ddb


class GroundStationMappingRepository:
    """Manage precomputed geographic relationships between grounds and AQI stations."""

    def __init__(self, settings: Settings | None = None, table: Any = None) -> None:
        self.settings = settings or get_settings()
        self._table = table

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
        return await run_ddb(self.get_for_ground_sync, ground_id)

    def put_mappings_sync(self, mappings: list[dict[str, Any]]) -> None:
        if not mappings:
            return
        table = self._get_table()
        with table.batch_writer() as batch:
            for row in mappings:
                batch.put_item(Item=native_to_decimal(row))

    async def put_mappings(self, mappings: list[dict[str, Any]]) -> None:
        await run_ddb(self.put_mappings_sync, mappings)
