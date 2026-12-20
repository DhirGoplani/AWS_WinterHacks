"""One-off migration: add the spatial/status GSIs to an EXISTING `grounds` table and
backfill the derived `geohash_prefix` attribute on existing items.

Usage:
    python scripts/add_ground_indexes.py              # create missing GSIs, then backfill
    python scripts/add_ground_indexes.py --skip-backfill

The backfill uses a single Scan; that is acceptable here because it is a one-time
migration, not a request path. Safe to re-run (idempotent).
"""
from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

import boto3
from botocore.exceptions import ClientError

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.config import get_settings
from app.repositories.ground_schema import GROUND_INDEX_ATTRIBUTES, ground_gsi_definitions
from app.utils.geohash import encode as geohash_encode, partition_prefix


def _describe(client, table: str) -> dict:
    return client.describe_table(TableName=table)["Table"]


def _wait_until_active(client, table: str, timeout_s: int = 1800) -> None:
    """Wait for the table and every GSI to be ACTIVE (index backfill can take minutes)."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        desc = _describe(client, table)
        statuses = [g["IndexStatus"] for g in desc.get("GlobalSecondaryIndexes", [])]
        if desc["TableStatus"] == "ACTIVE" and all(s == "ACTIVE" for s in statuses):
            return
        time.sleep(5)
    raise TimeoutError(f"{table} did not become ACTIVE within {timeout_s}s")


def ensure_indexes(client, settings) -> None:
    table = settings.grounds_table
    # DynamoDB allows only one GSI creation per UpdateTable call, so go one at a time.
    for gsi in ground_gsi_definitions(settings):
        existing = {g["IndexName"] for g in _describe(client, table).get("GlobalSecondaryIndexes", [])}
        if gsi["IndexName"] in existing:
            print(f"index {gsi['IndexName']}: exists")
            continue
        key_attrs = {k["AttributeName"] for k in gsi["KeySchema"]}
        client.update_table(
            TableName=table,
            AttributeDefinitions=[a for a in GROUND_INDEX_ATTRIBUTES if a["AttributeName"] in key_attrs],
            GlobalSecondaryIndexUpdates=[{"Create": gsi}],
        )
        print(f"index {gsi['IndexName']}: creating (waiting for ACTIVE)...")
        _wait_until_active(client, table)
        print(f"index {gsi['IndexName']}: active")


def backfill_geohash_prefix(resource, settings) -> tuple[int, int]:
    table = resource.Table(settings.grounds_table)
    updated = skipped = 0
    kwargs: dict = {}
    while True:
        resp = table.scan(**kwargs)
        for item in resp.get("Items", []):
            if item.get("geohash_prefix"):
                continue
            gh = item.get("geohash")
            if not gh and item.get("latitude") is not None and item.get("longitude") is not None:
                gh = geohash_encode(float(item["latitude"]), float(item["longitude"]), precision=6)
            if not gh:
                skipped += 1
                print(f"skip {item.get('ground_id')}: no geohash or coordinates")
                continue
            try:
                table.update_item(
                    Key={"ground_id": item["ground_id"]},
                    UpdateExpression="SET geohash = :g, geohash_prefix = :p",
                    ConditionExpression="attribute_exists(ground_id)",
                    ExpressionAttributeValues={":g": gh, ":p": partition_prefix(gh)},
                )
                updated += 1
            except ClientError as exc:
                if exc.response["Error"]["Code"] != "ConditionalCheckFailedException":
                    raise
        if "LastEvaluatedKey" not in resp:
            return updated, skipped
        kwargs["ExclusiveStartKey"] = resp["LastEvaluatedKey"]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--skip-backfill", action="store_true")
    args = parser.parse_args()

    settings = get_settings()
    region = os.getenv("AWS_REGION", settings.aws_region)
    client = boto3.client("dynamodb", region_name=region)
    resource = boto3.resource("dynamodb", region_name=region)

    ensure_indexes(client, settings)
    if not args.skip_backfill:
        updated, skipped = backfill_geohash_prefix(resource, settings)
        print(f"backfill: updated={updated} skipped={skipped}")
    print(f"region={region} table={settings.grounds_table} done")


if __name__ == "__main__":
    main()
