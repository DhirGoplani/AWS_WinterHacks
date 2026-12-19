"""Evidence confidence and multi-station agreement scoring (Section 6.7 & 6.8)."""
from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import median

from app.schemas.environment import GroundStationEvidence
from app.schemas.recommendation import ConfidenceComponents, ConfidenceResult
from app.utils.datetime_utils import parse_iso_utc


@dataclass(frozen=True)
class AgreementResult:
    """Multi-station agreement output."""

    score: float | None
    stations_used: int
    spread_ratio: float | None
    warning: str | None = None


def _pollutant_signature(st: GroundStationEvidence) -> tuple | None:
    if not st.pollutants:
        return None
    p = st.pollutants
    return (p.pm25, p.pm10, p.no2, p.o3, p.so2, p.co, p.nh3)


def compute_station_agreement(
    candidates: list[GroundStationEvidence],
    *,
    max_time_diff_minutes: float = 90.0,
) -> AgreementResult:
    """Compare independent stations with close observation timestamps using MAD.

    Returns score=None (unavailable, NOT 100) when fewer than 2 comparable stations exist.
    """
    valid = [
        c
        for c in candidates
        if c.freshness != "unknown"
        and c.latest_reading_at is not None
        and (c.aqi is not None or (c.pollutants and c.pollutants.pm25 is not None))
    ]
    if len(valid) < 2:
        return AgreementResult(
            score=None,
            stations_used=len(valid),
            spread_ratio=None,
            warning="Only one valid station available; multi-station agreement unavailable."
            if len(valid) == 1
            else "No valid stations available for comparison.",
        )

    anchor = valid[0]
    anchor_dt = parse_iso_utc(anchor.latest_reading_at)
    if anchor_dt is None:
        return AgreementResult(score=None, stations_used=0, spread_ratio=None)

    comparable: list[float] = []
    seen_ids: set[str] = set()
    seen_signatures: set[tuple] = set()

    use_aqi = anchor.aqi is not None
    for st in valid:
        if st.station_id in seen_ids:
            continue
        dt = parse_iso_utc(st.latest_reading_at)
        if dt is None:
            continue
        if abs((dt - anchor_dt).total_seconds()) / 60.0 > max_time_diff_minutes:
            continue

        # Avoid double-counting stations that appear to mirror an identical feed vector
        sig = _pollutant_signature(st)
        if sig is not None and sig in seen_signatures:
            continue

        metric = st.aqi if (use_aqi and st.aqi is not None) else (st.pollutants.pm25 if st.pollutants else None)
        if metric is None:
            continue

        seen_ids.add(st.station_id)
        if sig is not None:
            seen_signatures.add(sig)
        comparable.append(float(metric))

    if len(comparable) < 2:
        return AgreementResult(
            score=None,
            stations_used=len(comparable),
            spread_ratio=None,
            warning="Too few comparable independent stations within time window.",
        )

    med = median(comparable)
    mad = median([abs(v - med) for v in comparable])
    denom = max(med, 25.0)
    spread_ratio = round(mad / denom, 3)

    # spread_ratio 0.0 -> 100, >= 0.5 -> 0
    score = round(max(0.0, min(100.0, 100.0 * (1.0 - (spread_ratio / 0.5)))), 1)
    warning = (
        f"Nearby stations show moderate/high disagreement (spread={spread_ratio:.2f})."
        if score < 60.0
        else None
    )
    return AgreementResult(
        score=score,
        stations_used=len(comparable),
        spread_ratio=spread_ratio,
        warning=warning,
    )


def compute_completeness_score(st: GroundStationEvidence) -> float:
    """Score 0-100 based on presence of core particulate/gas pollutant fields."""
    if st.pollutants is None or st.freshness == "unknown":
        return 0.0
    p = st.pollutants
    score = 0.0
    if p.pm25 is not None:
        score += 35.0
    if p.pm10 is not None:
        score += 30.0
    other_count = sum(1 for v in (p.no2, p.o3, p.so2, p.co, p.nh3) if v is not None)
    score += min(35.0, other_count * 12.0)
    return round(min(100.0, score), 1)


def compute_confidence(
    primary: GroundStationEvidence | None,
    candidates: list[GroundStationEvidence],
) -> tuple[ConfidenceResult, AgreementResult]:
    """Compute 0-100 evidence confidence score and level (Section 6.7)."""
    agreement = compute_station_agreement(candidates)

    if primary is None or primary.freshness == "unknown" or primary.reading_age_minutes is None:
        result = ConfidenceResult(
            score=0.0,
            level="insufficient",
            reasons=["No valid recent station observation available"],
            components=ConfidenceComponents(
                freshness_score=0.0,
                distance_score=0.0,
                station_agreement_score=None,
                completeness_score=0.0,
            ),
        )
        return result, agreement

    freshness_score = round(100.0 * math.exp(-max(0.0, primary.reading_age_minutes) / 60.0), 1)
    distance_score = round(100.0 * math.exp(-max(0.0, primary.distance_km) / 3.0), 1)
    completeness_score = compute_completeness_score(primary)
    agreement_component = agreement.score if agreement.score is not None else 0.0

    weighted = round(
        0.35 * freshness_score
        + 0.30 * distance_score
        + 0.20 * agreement_component
        + 0.15 * completeness_score,
        1,
    )

    if primary.aqi is None and (primary.pollutants is None or primary.pollutants.pm25 is None):
        level = "insufficient"
    elif weighted >= 80.0:
        level = "high"
    elif weighted >= 55.0:
        level = "medium"
    elif weighted >= 30.0:
        level = "low"
    else:
        level = "insufficient"

    # Never label very stale (>3h) or very distant (>10km) evidence as high confidence
    if primary.freshness == "very_stale" or primary.distance_band == "very_distant":
        if level in ("high", "medium"):
            level = "low"
        weighted = min(weighted, 49.0)

    reasons: list[str] = []
    if primary.distance_km <= 3.0:
        reasons.append(f"Nearby station ({primary.distance_km:.1f} km)")
    else:
        reasons.append(f"Distant station ({primary.distance_km:.1f} km)")

    age_int = int(round(primary.reading_age_minutes))
    if primary.freshness in ("fresh", "aging"):
        reasons.append(f"Observation {age_int} minutes old")
    else:
        reasons.append(f"Stale observation ({age_int} minutes old)")

    if agreement.score is not None:
        reasons.append(f"{agreement.stations_used} comparable stations used")
    else:
        reasons.append("Single-station evidence (agreement unavailable)")

    result = ConfidenceResult(
        score=weighted,
        level=level,
        reasons=reasons,
        components=ConfidenceComponents(
            freshness_score=freshness_score,
            distance_score=distance_score,
            station_agreement_score=agreement.score,
            completeness_score=completeness_score,
        ),
    )
    return result, agreement
