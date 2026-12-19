"""UTC ISO-8601 timestamp helpers and reading-age calculations."""
from __future__ import annotations

from datetime import datetime, timezone


def utc_now() -> datetime:
    """Return current timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def to_utc_iso(dt: datetime) -> str:
    """Format a datetime as ISO-8601 UTC with trailing 'Z'."""
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    else:
        dt = dt.astimezone(timezone.utc)
    return dt.isoformat(timespec="seconds").replace("+00:00", "Z")


def parse_iso_utc(raw: str | None) -> datetime | None:
    """Parse an ISO-8601 timestamp string into an aware UTC datetime.

    Returns None when missing or malformed. Rejects naive/ambiguous formats
    without assuming local time by treating naive ISO strings as UTC only when
    explicitly formatted as ISO-8601 date-time.
    """
    if not raw or not isinstance(raw, str):
        return None
    text = raw.strip()
    if not text:
        return None
    if text.endswith("Z"):
        text = text[:-1] + "+00:00"
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def compute_reading_age_minutes(
    observed_at: datetime | str | None,
    *,
    now: datetime | None = None,
    max_future_skew_seconds: int = 120,
) -> tuple[float | None, bool, bool]:
    """Compute reading age in minutes from observation timestamp.

    Returns:
        (age_minutes, is_malformed, is_future_skewed)
        - age_minutes is None if timestamp is missing/malformed or future-skewed.
    """
    if observed_at is None:
        return None, True, False
    dt = parse_iso_utc(observed_at) if isinstance(observed_at, str) else observed_at
    if dt is None:
        return None, True, False
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)

    ref = now or utc_now()
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=timezone.utc)

    delta_seconds = (ref - dt).total_seconds()
    if delta_seconds < -max_future_skew_seconds:
        return None, False, True
    if delta_seconds < 0:
        return 0.0, False, False
    return round(delta_seconds / 60.0, 2), False, False
