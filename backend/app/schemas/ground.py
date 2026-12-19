"""Ground schemas matching Section 4.2 and Section 5.5 D/E."""
from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

GroundType = Literal["cricket_ground", "stadium", "sports_complex", "other"]
AccessType = Literal["public", "private", "restricted", "unknown"]
VerificationStatus = Literal["pending", "verified", "rejected"]
SourceType = Literal["manual", "osm", "maps_provider"]


class GroundSummary(BaseModel):
    """List item returned by GET /api/v1/grounds."""

    ground_id: str
    ground_name: str
    city: str | None = None
    state: str | None = None
    latitude: float
    longitude: float
    distance_km: float
    ground_type: str
    access_type: str
    access_verified: bool = False
    verification_status: str


class GroundDetail(BaseModel):
    """Full ground record returned by GET /api/v1/grounds/{ground_id}."""

    ground_id: str
    ground_name: str
    description: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    pincode: str | None = None
    latitude: float
    longitude: float
    geohash: str | None = None
    ground_type: str
    access_type: str
    access_verified: bool = False
    surface_type: str | None = None
    source_type: str
    source_reference: str | None = None
    verification_status: str
    image_url: str | None = None
    created_at: str | None = None
    updated_at: str | None = None


class GroundListData(BaseModel):
    """Paginated grounds list payload."""

    items: list[GroundSummary]
    next_cursor: str | None = None


class GroundCreateRequest(BaseModel):
    """Admin payload for creating a ground record."""

    ground_name: str = Field(min_length=2, max_length=160)
    description: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    pincode: str | None = None
    latitude: float = Field(ge=-90.0, le=90.0)
    longitude: float = Field(ge=-180.0, le=180.0)
    ground_type: GroundType = "cricket_ground"
    access_type: AccessType = "unknown"
    access_verified: bool = False
    surface_type: str | None = None
    source_type: SourceType = "manual"
    source_reference: str | None = None
    verification_status: VerificationStatus = "verified"
    image_url: str | None = None


class GroundUpdateRequest(BaseModel):
    """Admin payload for updating or verifying an existing ground."""

    ground_name: str | None = Field(default=None, min_length=2, max_length=160)
    description: str | None = None
    address: str | None = None
    city: str | None = None
    state: str | None = None
    pincode: str | None = None
    ground_type: GroundType | None = None
    access_type: AccessType | None = None
    access_verified: bool | None = None
    surface_type: str | None = None
    verification_status: VerificationStatus | None = None
    image_url: str | None = None
