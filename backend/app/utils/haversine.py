"""Haversine distance and coordinate validation utilities (Section 6.3)."""
from __future__ import annotations

import math

from fastapi import status

from app.core.exceptions import AppError

EARTH_RADIUS_KM = 6371.0


def validate_coordinates(latitude: float, longitude: float) -> tuple[float, float]:
    """Validate WGS84 coordinates and raise INVALID_COORDINATES if out of bounds."""
    if not (-90.0 <= latitude <= 90.0) or math.isnan(latitude) or math.isinf(latitude):
        raise AppError(
            code="INVALID_COORDINATES",
            message="Latitude must be between -90 and 90.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    if not (-180.0 <= longitude <= 180.0) or math.isnan(longitude) or math.isinf(longitude):
        raise AppError(
            code="INVALID_COORDINATES",
            message="Longitude must be between -180 and 180.",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    return float(latitude), float(longitude)


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Calculate great-circle distance in kilometers between two WGS84 points."""
    dlat = math.radians(lat2 - lat1)
    dlon = math.radians(lon2 - lon1)
    a = (
        math.sin(dlat / 2) ** 2
        + math.cos(math.radians(lat1)) * math.cos(math.radians(lat2)) * math.sin(dlon / 2) ** 2
    )
    return 2.0 * EARTH_RADIUS_KM * math.asin(min(1.0, math.sqrt(a)))
