"""Repository for `meteo_hourly` and `meteo_locations` DynamoDB tables."""
from __future__ import annotations

from typing import Any

from boto3.dynamodb.conditions import Key

from app.core.config import Settings, get_settings
from app.repositories.aqi import is_not_expired
from app.repositories.dynamodb import decimal_to_native, get_dynamodb_resource, run_ddb


class WeatherRepository:
    """Data access layer for DynamoDB meteo tables."""

    def __init__(
        self,
        settings: Settings | None = None,
        hourly_table: Any = None,
        locations_table: Any = None,
    ) -> None:
        self.settings = settings or get_settings()
        self._hourly_table = hourly_table
        self._locations_table = locations_table

    def _get_hourly_table(self):
        if self._hourly_table is not None:
            return self._hourly_table
        return get_dynamodb_resource(self.settings.aws_region).Table(self.settings.meteo_hourly_table)

    def _get_locations_table(self):
        if self._locations_table is not None:
            return self._locations_table
        return get_dynamodb_resource(self.settings.aws_region).Table(self.settings.meteo_locations_table)

    def list_locations_sync(self) -> list[dict[str, Any]]:
        table = self._get_locations_table()
        items: list[dict[str, Any]] = []
        resp = table.scan()
        items.extend(decimal_to_native(resp.get("Items", [])))
        while "LastEvaluatedKey" in resp:
            resp = table.scan(ExclusiveStartKey=resp["LastEvaluatedKey"])
            items.extend(decimal_to_native(resp.get("Items", [])))
        return items

    async def list_locations(self) -> list[dict[str, Any]]:
        return await run_ddb(self.list_locations_sync)

    def get_hourly_range_sync(
        self,
        location_id: str,
        from_iso: str,
        to_iso: str,
        now_epoch: int | None = None,
    ) -> list[dict[str, Any]]:
        table = self._get_hourly_table()
        items: list[dict[str, Any]] = []
        resp = table.query(
            KeyConditionExpression=Key("location_id").eq(location_id)
            & Key("ts_iso").between(from_iso, to_iso),
            ScanIndexForward=True,
        )
        for raw in resp.get("Items", []):
            item = decimal_to_native(raw)
            if is_not_expired(item, now_epoch=now_epoch):
                items.append(item)
        while "LastEvaluatedKey" in resp:
            resp = table.query(
                KeyConditionExpression=Key("location_id").eq(location_id)
                & Key("ts_iso").between(from_iso, to_iso),
                ScanIndexForward=True,
                ExclusiveStartKey=resp["LastEvaluatedKey"],
            )
            for raw in resp.get("Items", []):
                item = decimal_to_native(raw)
                if is_not_expired(item, now_epoch=now_epoch):
                    items.append(item)
        return items

    async def get_hourly_range(
        self,
        location_id: str,
        from_iso: str,
        to_iso: str,
        now_epoch: int | None = None,
    ) -> list[dict[str, Any]]:
        return await run_ddb(self.get_hourly_range_sync, location_id, from_iso, to_iso, now_epoch)
