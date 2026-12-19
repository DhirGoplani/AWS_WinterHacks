"""Pagination cursor and spatial deduplication helpers."""
from __future__ import annotations

import base64
import json
import re
from typing import Any

from fastapi import status

from app.core.exceptions import AppError
from app.utils.haversine import haversine_km


def encode_cursor(payload: dict[str, Any]) -> str:
    """Encode pagination state as URL-safe base64 JSON."""
    raw = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def decode_cursor(cursor: str | None) -> dict[str, Any] | None:
    """Decode an opaque pagination cursor or raise 400 on tampering."""
    if not cursor:
        return None
    try:
        raw = base64.urlsafe_b64decode(cursor.encode("ascii"))
        data = json.loads(raw.decode("utf-8"))
        if not isinstance(data, dict):
            raise ValueError("Cursor must decode to a JSON object")
        return data
    except Exception as exc:
        raise AppError(
            code="INVALID_CURSOR",
            message="Pagination cursor is invalid.",
            status_code=status.HTTP_400_BAD_REQUEST,
        ) from exc


def normalize_name(name: str | None) -> str:
    """Normalize a ground name for duplicate detection."""
    return re.sub(r"[^a-z0-9]+", " ", (name or "").lower()).strip()


def deduplicate_grounds(candidates: list[dict[str, Any]], proximity_km: float = 0.15) -> list[dict[str, Any]]:
    """Deduplicate grounds by provider source_reference or name + coordinate proximity (Section 6.2)."""
    kept: list[dict[str, Any]] = []
    seen_refs: set[str] = set()

    for item in candidates:
        ref = item.get("source_reference")
        if ref and ref in seen_refs:
            continue

        item_name = normalize_name(item.get("ground_name"))
        lat = item.get("latitude")
        lon = item.get("longitude")

        is_dup = False
        if lat is not None and lon is not None:
            for existing in kept:
                ex_lat = existing.get("latitude")
                ex_lon = existing.get("longitude")
                if ex_lat is None or ex_lon is None:
                    continue
                if haversine_km(float(lat), float(lon), float(ex_lat), float(ex_lon)) <= proximity_km:
                    ex_name = normalize_name(existing.get("ground_name"))
                    if item_name == ex_name or (item_name and ex_name and (item_name in ex_name or ex_name in item_name)):
                        is_dup = True
                        break
        if is_dup:
            continue

        if ref:
            seen_refs.add(ref)
        kept.append(item)

    return kept
