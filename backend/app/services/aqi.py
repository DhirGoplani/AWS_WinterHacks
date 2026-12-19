"""Official Indian CPCB National Air Quality Index (NAQI) calculation (Section 6.9)."""
from __future__ import annotations

from dataclasses import dataclass

from app.schemas.station import PollutantsPayload

# Breakpoints: (conc_low, conc_high, aqi_low, aqi_high)
_CPCB_BREAKPOINTS: dict[str, list[tuple[float, float, int, int]]] = {
    "pm25": [
        (0.0, 30.0, 0, 50),
        (30.0, 60.0, 51, 100),
        (60.0, 90.0, 101, 200),
        (90.0, 120.0, 201, 300),
        (120.0, 250.0, 301, 400),
        (250.0, 500.0, 401, 500),
    ],
    "pm10": [
        (0.0, 50.0, 0, 50),
        (50.0, 100.0, 51, 100),
        (100.0, 250.0, 101, 200),
        (250.0, 350.0, 201, 300),
        (350.0, 430.0, 301, 400),
        (430.0, 1000.0, 401, 500),
    ],
    "no2": [
        (0.0, 40.0, 0, 50),
        (40.0, 80.0, 51, 100),
        (80.0, 180.0, 101, 200),
        (180.0, 280.0, 201, 300),
        (280.0, 400.0, 301, 400),
        (400.0, 1000.0, 401, 500),
    ],
    "o3": [
        (0.0, 50.0, 0, 50),
        (50.0, 100.0, 51, 100),
        (100.0, 168.0, 101, 200),
        (168.0, 208.0, 201, 300),
        (208.0, 748.0, 301, 400),
        (748.0, 1500.0, 401, 500),
    ],
    "so2": [
        (0.0, 40.0, 0, 50),
        (40.0, 80.0, 51, 100),
        (80.0, 380.0, 101, 200),
        (380.0, 800.0, 201, 300),
        (800.0, 1600.0, 301, 400),
        (1600.0, 3000.0, 401, 500),
    ],
    "nh3": [
        (0.0, 200.0, 0, 50),
        (200.0, 400.0, 51, 100),
        (400.0, 800.0, 101, 200),
        (800.0, 1200.0, 201, 300),
        (1200.0, 1800.0, 301, 400),
        (1800.0, 3000.0, 401, 500),
    ],
    # Official CPCB CO breakpoints are in mg/m3 (only apply when unit is verified mg/m3)
    "co_mg_m3": [
        (0.0, 1.0, 0, 50),
        (1.0, 2.0, 51, 100),
        (2.0, 10.0, 101, 200),
        (10.0, 17.0, 201, 300),
        (17.0, 34.0, 301, 400),
        (34.0, 100.0, 401, 500),
    ],
}


def cpcb_category(aqi_value: float | None) -> str | None:
    """Return official CPCB AQI category label for a numeric AQI value."""
    if aqi_value is None:
        return None
    if aqi_value <= 50:
        return "Good"
    if aqi_value <= 100:
        return "Satisfactory"
    if aqi_value <= 200:
        return "Moderate"
    if aqi_value <= 300:
        return "Poor"
    if aqi_value <= 400:
        return "Very Poor"
    return "Severe"


def compute_sub_index(pollutant: str, concentration: float | None) -> float | None:
    """Compute linear interpolated CPCB sub-index for one pollutant."""
    if concentration is None or concentration < 0:
        return None
    table = _CPCB_BREAKPOINTS.get(pollutant)
    if not table:
        return None
    for c_low, c_high, i_low, i_high in table:
        if concentration <= c_high:
            if c_high == c_low:
                return float(i_high)
            val = ((i_high - i_low) / (c_high - c_low)) * (concentration - c_low) + i_low
            return round(val, 1)
    return 500.0


@dataclass(frozen=True)
class CpcbAqiResult:
    """Calculated CPCB AQI output with completeness metadata."""

    aqi: float | None
    category: str | None
    dominant_pollutant: str | None
    sub_indices: dict[str, float]
    meets_full_cpcb_rule: bool
    warnings: list[str]


def calculate_cpcb_aqi(
    pollutants: PollutantsPayload,
    *,
    co_unit: str | None = None,
) -> CpcbAqiResult:
    """Calculate CPCB AQI from available pollutants without inventing averages.

    Official CPCB rules require >= 3 pollutants with at least one of PM2.5 or PM10.
    If PM2.5 or PM10 is present with fewer than 3 pollutants, we still return the
    max sub-index but flag incomplete pollutant coverage in warnings.
    """
    sub_indices: dict[str, float] = {}
    for key in ("pm25", "pm10", "no2", "o3", "so2", "nh3"):
        val = getattr(pollutants, key)
        sub = compute_sub_index(key, val)
        if sub is not None:
            sub_indices[key] = sub

    if pollutants.co is not None and co_unit == "mg/m3":
        co_sub = compute_sub_index("co_mg_m3", pollutants.co)
        if co_sub is not None:
            sub_indices["co"] = co_sub

    has_particulate = ("pm25" in sub_indices) or ("pm10" in sub_indices)
    total_reported = sum(
        1 for key in ("pm25", "pm10", "no2", "o3", "so2", "co", "nh3") if getattr(pollutants, key) is not None
    )
    meets_full_rule = has_particulate and len(sub_indices) >= 3

    warnings: list[str] = []
    if not sub_indices or not has_particulate:
        warnings.append("Insufficient pollutant coverage (PM2.5 or PM10 required for CPCB AQI).")
        return CpcbAqiResult(
            aqi=None,
            category=None,
            dominant_pollutant=None,
            sub_indices=sub_indices,
            meets_full_cpcb_rule=False,
            warnings=warnings,
        )

    if not meets_full_rule:
        warnings.append(
            f"Partial pollutant coverage ({total_reported} pollutant(s) reported; CPCB standard prefers >= 3)."
        )

    dominant = max(sub_indices, key=lambda k: sub_indices[k])
    aqi_val = round(sub_indices[dominant], 0)
    return CpcbAqiResult(
        aqi=aqi_val,
        category=cpcb_category(aqi_val),
        dominant_pollutant=dominant,
        sub_indices=sub_indices,
        meets_full_cpcb_rule=meets_full_rule,
        warnings=warnings,
    )
