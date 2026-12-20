"""Index definitions for the `grounds` table, shared by create/migration scripts."""
from __future__ import annotations

from typing import Any

from app.core.config import Settings

GROUND_INDEX_ATTRIBUTES: list[dict[str, str]] = [
    {"AttributeName": "geohash_prefix", "AttributeType": "S"},
    {"AttributeName": "geohash", "AttributeType": "S"},
    {"AttributeName": "verification_status", "AttributeType": "S"},
    {"AttributeName": "created_at", "AttributeType": "S"},
]


def ground_gsi_definitions(settings: Settings) -> list[dict[str, Any]]:
    """GSIs for the grounds table (table is PAY_PER_REQUEST, so no throughput settings).

    geohash index:  PK = geohash_prefix (first 4 chars), SK = full geohash.
                    Serves the spatial search (centre cell + 8 neighbours).
    status index:   PK = verification_status, SK = created_at.
                    Serves the admin "pending" queue without a table scan.
    """
    return [
        {
            "IndexName": settings.grounds_geohash_index,
            "KeySchema": [
                {"AttributeName": "geohash_prefix", "KeyType": "HASH"},
                {"AttributeName": "geohash", "KeyType": "RANGE"},
            ],
            "Projection": {"ProjectionType": "ALL"},
        },
        {
            "IndexName": settings.grounds_status_index,
            "KeySchema": [
                {"AttributeName": "verification_status", "KeyType": "HASH"},
                {"AttributeName": "created_at", "KeyType": "RANGE"},
            ],
            "Projection": {"ProjectionType": "ALL"},
        },
    ]
