"""Create the new ClearPlay DynamoDB tables (grounds and ground_station_mapping).

Usage:
    python scripts/create_tables.py
    AWS_REGION=ap-southeast-2 python scripts/create_tables.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.config import get_settings


def ensure_table(client, table_name: str, key_schema: list[dict], attr_defs: list[dict]) -> str:
    """Create a PAY_PER_REQUEST DynamoDB table if it does not already exist."""
    try:
        client.describe_table(TableName=table_name)
        return "exists"
    except ClientError as exc:
        if exc.response["Error"]["Code"] != "ResourceNotFoundException":
            raise

    client.create_table(
        TableName=table_name,
        KeySchema=key_schema,
        AttributeDefinitions=attr_defs,
        BillingMode="PAY_PER_REQUEST",
    )
    waiter = client.get_waiter("table_exists")
    waiter.wait(TableName=table_name)
    return "created"


def main() -> None:
    settings = get_settings()
    region = os.getenv("AWS_REGION", settings.aws_region)
    client = boto3.client("dynamodb", region_name=region)

    grounds_status = ensure_table(
        client,
        settings.grounds_table,
        key_schema=[{"AttributeName": "ground_id", "KeyType": "HASH"}],
        attr_defs=[{"AttributeName": "ground_id", "AttributeType": "S"}],
    )
    mapping_status = ensure_table(
        client,
        settings.ground_station_mapping_table,
        key_schema=[
            {"AttributeName": "ground_id", "KeyType": "HASH"},
            {"AttributeName": "station_id", "KeyType": "RANGE"},
        ],
        attr_defs=[
            {"AttributeName": "ground_id", "AttributeType": "S"},
            {"AttributeName": "station_id", "AttributeType": "S"},
        ],
    )
    print(
        f"region={region} {settings.grounds_table}={grounds_status} "
        f"{settings.ground_station_mapping_table}={mapping_status}"
    )


if __name__ == "__main__":
    main()
