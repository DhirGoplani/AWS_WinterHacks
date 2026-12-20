"""Helpers that emulate DynamoDB GSI Query on the `grounds` table in unit tests."""
from __future__ import annotations

from typing import Any


def _flatten(cond: Any) -> list[tuple[str, str, Any]]:
    """Flatten a boto3 Key condition into (attribute, operator, value) triples."""
    ops = []
    name = getattr(getattr(cond, "_values", [None])[0], "name", None)
    if name is not None:
        ops.append((name, cond.expression_operator, cond._values[1]))
    else:
        for sub in cond._values:
            ops.extend(_flatten(sub))
    return ops


def query_grounds_index(items: list[dict], **kwargs: Any) -> dict:
    """Emulate Query on geohash-index / verification-status-index (sparse, 1 item/page cap)."""
    assert kwargs.get("IndexName"), "grounds must be read through a GSI, not a scan"
    conds = _flatten(kwargs["KeyConditionExpression"])
    matched = []
    for item in items:
        # Sparse index: an item is only visible if it carries the index partition attribute.
        row = dict(item)
        if "geohash" in row and "geohash_prefix" not in row:
            row["geohash_prefix"] = row["geohash"][:4]
        ok = True
        for attr, op, value in conds:
            have = row.get(attr)
            if have is None:
                ok = False
            elif op == "=":
                ok &= have == value
            elif op == "begins_with":
                ok &= str(have).startswith(value)
        if ok:
            matched.append(item)
    start = int(kwargs.get("ExclusiveStartKey", {}).get("idx", 0))
    page = matched[start : start + 2]  # tiny pages exercise LastEvaluatedKey pagination
    resp: dict = {"Items": page}
    if start + 2 < len(matched):
        resp["LastEvaluatedKey"] = {"idx": start + 2}
    return resp


def forbid_scan(*_a: Any, **_k: Any):
    raise AssertionError("grounds table must not be scanned on request paths")
