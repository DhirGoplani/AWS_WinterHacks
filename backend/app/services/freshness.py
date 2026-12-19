"""Reading freshness and station distance classification heuristics (Section 6.5 & 6.6)."""
from __future__ import annotations

from app.core.config import Settings, get_settings


def classify_freshness(
    age_minutes: float | None,
    *,
    is_malformed: bool = False,
    is_future_skewed: bool = False,
    settings: Settings | None = None,
) -> str:
    """Classify reading age into fresh | aging | stale | very_stale | unknown."""
    if is_malformed or is_future_skewed or age_minutes is None or age_minutes < 0:
        return "unknown"

    cfg = settings or get_settings()
    if age_minutes <= cfg.fresh_minutes:
        return "fresh"
    if age_minutes <= cfg.aging_minutes:
        return "aging"
    if age_minutes <= cfg.stale_minutes:
        return "stale"
    return "very_stale"


def classify_distance(distance_km: float | None) -> str:
    """Classify ground-to-station distance into heuristic bands (Section 6.6)."""
    if distance_km is None or distance_km < 0:
        return "unknown"
    if distance_km <= 1.0:
        return "very_close"
    if distance_km <= 3.0:
        return "nearby"
    if distance_km <= 5.0:
        return "moderate"
    if distance_km <= 10.0:
        return "distant"
    return "very_distant"
