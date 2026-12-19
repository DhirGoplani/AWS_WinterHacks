"""DynamoDB client/resource helpers, Decimal serialization, and threadpool isolation."""
from __future__ import annotations

from collections.abc import Callable
from decimal import Decimal
from functools import lru_cache
from typing import Any, TypeVar

import boto3
from anyio import to_thread
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from app.core.config import Settings, get_settings

T = TypeVar("T")


def decimal_to_native(value: Any) -> Any:
    """Recursively convert DynamoDB Decimal values to int or float for JSON."""
    if isinstance(value, Decimal):
        if value % 1 == 0:
            return int(value)
        return float(value)
    if isinstance(value, list):
        return [decimal_to_native(item) for item in value]
    if isinstance(value, dict):
        return {key: decimal_to_native(val) for key, val in value.items()}
    return value


def native_to_decimal(value: Any) -> Any:
    """Recursively convert Python floats to Decimal for DynamoDB writes."""
    if isinstance(value, bool):
        return value
    if isinstance(value, float):
        return Decimal(str(value))
    if isinstance(value, list):
        return [native_to_decimal(item) for item in value]
    if isinstance(value, dict):
        return {key: native_to_decimal(val) for key, val in value.items() if val is not None}
    return value


@lru_cache(maxsize=4)
def get_dynamodb_resource(region_name: str):
    """Return a cached boto3 DynamoDB resource configured with bounded retries/timeouts."""
    boto_config = Config(
        region_name=region_name,
        connect_timeout=5,
        read_timeout=10,
        retries={"max_attempts": 3, "mode": "standard"},
    )
    return boto3.resource("dynamodb", region_name=region_name, config=boto_config)


@lru_cache(maxsize=4)
def get_dynamodb_client(region_name: str):
    """Return a cached boto3 DynamoDB low-level client."""
    boto_config = Config(
        region_name=region_name,
        connect_timeout=5,
        read_timeout=10,
        retries={"max_attempts": 3, "mode": "standard"},
    )
    return boto3.client("dynamodb", region_name=region_name, config=boto_config)


async def run_ddb(func: Callable[..., T], *args: Any, **kwargs: Any) -> T:
    """Execute blocking boto3 calls off the FastAPI event loop."""
    return await to_thread.run_sync(lambda: func(*args, **kwargs))


class DynamoHealthChecker:
    """Check DynamoDB connectivity and table availability without exposing secrets."""

    def __init__(self, settings: Settings | None = None, client: Any = None) -> None:
        self.settings = settings or get_settings()
        self.client = client

    def _get_client(self):
        return self.client or get_dynamodb_client(self.settings.aws_region)

    def check_tables_sync(self) -> dict[str, str]:
        """Describe core existing tables to confirm connectivity."""
        client = self._get_client()
        required = [self.settings.aqi_stations_table, self.settings.aqi_readings_table]
        try:
            for table_name in required:
                resp = client.describe_table(TableName=table_name)
                status = resp.get("Table", {}).get("TableStatus", "UNKNOWN")
                if status != "ACTIVE":
                    return {
                        "status": "degraded",
                        "message": f"Table {table_name} status is {status}",
                    }
            return {"status": "ok"}
        except (ClientError, BotoCoreError) as exc:
            code = exc.response.get("Error", {}).get("Code") if isinstance(exc, ClientError) else type(exc).__name__
            return {"status": "unavailable", "message": f"DynamoDB check failed ({code})"}
        except Exception:
            return {"status": "unavailable", "message": "DynamoDB check failed"}

    async def check_tables(self) -> dict[str, str]:
        return await run_ddb(self.check_tables_sync)
