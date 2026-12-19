"""Protected admin ground curation and verification routes (Section 5.5 P)."""
from __future__ import annotations

import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, status

from app.core.config import Settings
from app.core.dependencies import get_app_settings, get_request_id, require_admin_key
from app.core.exceptions import AppError
from app.providers.ground_discovery.osm import OsmOverpassProvider
from app.repositories.ground import GroundRepository
from app.repositories.mapping import GroundStationMappingRepository
from app.repositories.station import StationRepository
from app.schemas.common import ApiResponse, ok_response
from app.schemas.ground import (
    GroundCreateRequest,
    GroundDetail,
    GroundUpdateRequest,
)
from app.services.geo import deduplicate_grounds
from app.services.ground import GroundService
from app.utils.datetime_utils import to_utc_iso, utc_now
from app.utils.geohash import encode as geohash_encode
from app.utils.haversine import haversine_km, validate_coordinates

router = APIRouter(
    prefix="/admin/grounds",
    tags=["admin"],
    dependencies=[Depends(require_admin_key)],
)


class AdminGroundService:
    """Manage ground creation, verification updates, and candidate discovery."""

    def __init__(
        self,
        ground_repo: GroundRepository | None = None,
        station_repo: StationRepository | None = None,
        mapping_repo: GroundStationMappingRepository | None = None,
        discovery_provider: OsmOverpassProvider | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.ground_repo = ground_repo or GroundRepository(settings=settings)
        self.station_repo = station_repo or StationRepository(settings=settings)
        self.mapping_repo = mapping_repo or GroundStationMappingRepository(settings=settings)
        self.discovery_provider = discovery_provider or OsmOverpassProvider(settings=settings)

    async def create_ground(self, payload: GroundCreateRequest, settings: Settings) -> GroundDetail:
        now_iso = to_utc_iso(utc_now())
        ground_id = f"grd_{uuid.uuid4().hex[:12]}"
        item: dict[str, Any] = {
            "ground_id": ground_id,
            **payload.model_dump(),
            "geohash": geohash_encode(payload.latitude, payload.longitude, precision=6),
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        saved = await self.ground_repo.put_ground(item)

        # Compute up to max_stations_per_ground nearest stations (Section 4.3)
        stations = await self.station_repo.list_all()
        nearby: list[tuple[float, dict[str, Any]]] = []
        for st in stations:
            if st.get("latitude") is None or st.get("longitude") is None:
                continue
            dist = haversine_km(payload.latitude, payload.longitude, float(st["latitude"]), float(st["longitude"]))
            if dist <= settings.station_match_radius_km:
                nearby.append((dist, st))
        nearby.sort(key=lambda pair: pair[0])

        mappings = [
            {
                "ground_id": ground_id,
                "station_id": st["station_id"],
                "distance_km": round(dist, 3),
                "mapping_method": "radius_search",
                "calculated_at": now_iso,
                "mapping_version": "v1",
            }
            for dist, st in nearby[: settings.max_stations_per_ground]
        ]
        if mappings:
            await self.mapping_repo.put_mappings(mappings)

        return GroundService._to_detail(saved)

    async def update_ground(self, ground_id: str, payload: GroundUpdateRequest) -> GroundDetail:
        updates = payload.model_dump(exclude_none=True)
        updates["updated_at"] = to_utc_iso(utc_now())
        updated = await self.ground_repo.update_ground(ground_id, updates)
        if not updated:
            raise AppError(
                code="GROUND_NOT_FOUND",
                message=f"Ground '{ground_id}' was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return GroundService._to_detail(updated)

    async def list_pending(self) -> list[GroundDetail]:
        items = await self.ground_repo.list_pending()
        return [GroundService._to_detail(item) for item in items]

    async def discover_preview(self, latitude: float, longitude: float, radius_km: float) -> list[GroundDetail]:
        lat, lon = validate_coordinates(latitude, longitude)
        candidates = await self.discovery_provider.discover(lat, lon, radius_km)
        deduped = deduplicate_grounds(candidates)
        return [GroundService._to_detail(item) for item in deduped]


_admin_ground_service = AdminGroundService()


def get_admin_ground_service() -> AdminGroundService:
    """Dependency provider for AdminGroundService (overridable in tests)."""
    return _admin_ground_service


@router.post("", status_code=status.HTTP_201_CREATED, response_model=ApiResponse[GroundDetail])
async def create_ground(
    payload: GroundCreateRequest,
    request_id: Annotated[str, Depends(get_request_id)],
    settings: Annotated[Settings, Depends(get_app_settings)],
    service: Annotated[AdminGroundService, Depends(get_admin_ground_service)],
) -> ApiResponse[GroundDetail]:
    """Create a new ground and compute initial nearby station mappings."""
    data = await service.create_ground(payload, settings)
    return ok_response(data, request_id)


@router.get("/pending", response_model=ApiResponse[list[GroundDetail]])
async def list_pending_grounds(
    request_id: Annotated[str, Depends(get_request_id)],
    service: Annotated[AdminGroundService, Depends(get_admin_ground_service)],
) -> ApiResponse[list[GroundDetail]]:
    """List pending ground candidates awaiting verification."""
    data = await service.list_pending()
    return ok_response(data, request_id)


@router.patch("/{ground_id}", response_model=ApiResponse[GroundDetail])
async def update_ground(
    ground_id: str,
    payload: GroundUpdateRequest,
    request_id: Annotated[str, Depends(get_request_id)],
    service: Annotated[AdminGroundService, Depends(get_admin_ground_service)],
) -> ApiResponse[GroundDetail]:
    """Update or verify an existing ground record."""
    data = await service.update_ground(ground_id, payload)
    return ok_response(data, request_id)


@router.post("/discover", response_model=ApiResponse[list[GroundDetail]])
async def discover_grounds_preview(
    request_id: Annotated[str, Depends(get_request_id)],
    service: Annotated[AdminGroundService, Depends(get_admin_ground_service)],
    latitude: float = Query(..., ge=-90, le=90),
    longitude: float = Query(..., ge=-180, le=180),
    radius_km: float = Query(10.0, gt=0, le=50),
) -> ApiResponse[list[GroundDetail]]:
    """Preview candidate cricket grounds from configured discovery provider."""
    data = await service.discover_preview(latitude, longitude, radius_km)
    return ok_response(data, request_id)
