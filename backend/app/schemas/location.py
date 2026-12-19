"""Location search schemas (Section 5.5 C)."""
from __future__ import annotations

from pydantic import BaseModel


class LocationResult(BaseModel):
    """Normalized geocoding match."""

    label: str
    city: str | None = None
    state: str | None = None
    country: str | None = None
    latitude: float
    longitude: float
    source: str


class LocationSearchData(BaseModel):
    """Payload for GET /api/v1/locations/search."""

    results: list[LocationResult]
