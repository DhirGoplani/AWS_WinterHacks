"""Ground discovery, search, filtering, and detail retrieval service."""
from __future__ import annotations

from typing import Any

from fastapi import status

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.repositories.ground import GroundRepository
from app.schemas.ground import GroundDetail, GroundListData, GroundSummary
from app.services.geo import decode_cursor, deduplicate_grounds, encode_cursor
from app.utils.geohash import search_cells
from app.utils.haversine import haversine_km, validate_coordinates


class GroundService:
    """Business logic for searching, filtering, and retrieving cricket grounds."""

    def __init__(
        self,
        ground_repo: GroundRepository | None = None,
        settings: Settings | None = None,
    ) -> None:
        self.settings = settings or get_settings()
        self.ground_repo = ground_repo or GroundRepository(settings=self.settings)

    async def search_grounds(
        self,
        *,
        latitude: float,
        longitude: float,
        radius_km: float | None = None,
        ground_type: str | None = None,
        access_type: str | None = None,
        verification_status: str | None = None,
        limit: int | None = None,
        cursor: str | None = None,
    ) -> GroundListData:
        lat, lon = validate_coordinates(latitude, longitude)
        effective_radius = radius_km if radius_km is not None else self.settings.default_search_radius_km
        if effective_radius <= 0 or effective_radius > self.settings.max_search_radius_km:
            raise AppError(
                code="INVALID_RADIUS",
                message=f"radius_km must be between 0 and {self.settings.max_search_radius_km}.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        page_size = limit if limit is not None else self.settings.max_grounds_per_response
        page_size = max(1, min(page_size, self.settings.max_grounds_per_response))

        offset = 0
        if cursor:
            decoded = decode_cursor(cursor)
            offset = int(decoded.get("offset", 0)) if decoded else 0
            if offset < 0:
                offset = 0

        cells = search_cells(lat, lon, effective_radius)
        raw_candidates = await self.ground_repo.list_by_geohash_prefixes(cells)
        deduped = deduplicate_grounds(raw_candidates)

        matched: list[GroundSummary] = []
        for item in deduped:
            g_lat = item.get("latitude")
            g_lon = item.get("longitude")
            if g_lat is None or g_lon is None:
                continue

            # Never return rejected grounds in public search (Section 6.11)
            v_status = str(item.get("verification_status") or "pending")
            if v_status == "rejected" and verification_status != "rejected":
                continue

            if ground_type and item.get("ground_type") != ground_type:
                continue
            if access_type and item.get("access_type") != access_type:
                continue
            if verification_status and v_status != verification_status:
                continue

            dist = haversine_km(lat, lon, float(g_lat), float(g_lon))
            if dist > effective_radius:
                continue

            matched.append(
                GroundSummary(
                    ground_id=str(item["ground_id"]),
                    ground_name=str(item["ground_name"]),
                    city=item.get("city"),
                    state=item.get("state"),
                    latitude=float(g_lat),
                    longitude=float(g_lon),
                    distance_km=round(dist, 2),
                    ground_type=str(item.get("ground_type") or "other"),
                    access_type=str(item.get("access_type") or "unknown"),
                    access_verified=bool(item.get("access_verified", False)),
                    verification_status=v_status,
                )
            )

        matched.sort(key=lambda g: (g.distance_km, g.ground_id))
        page_items = matched[offset : offset + page_size]
        next_cursor = (
            encode_cursor({"offset": offset + page_size})
            if (offset + page_size) < len(matched)
            else None
        )
        return GroundListData(items=page_items, next_cursor=next_cursor)

    async def get_ground(self, ground_id: str) -> GroundDetail:
        item = await self.ground_repo.get_by_id(ground_id)
        if not item:
            raise AppError(
                code="GROUND_NOT_FOUND",
                message=f"Ground '{ground_id}' was not found.",
                status_code=status.HTTP_404_NOT_FOUND,
            )
        return self._to_detail(item)

    @staticmethod
    def _to_detail(item: dict[str, Any]) -> GroundDetail:
        return GroundDetail(
            ground_id=str(item["ground_id"]),
            ground_name=str(item["ground_name"]),
            description=item.get("description"),
            address=item.get("address"),
            city=item.get("city"),
            state=item.get("state"),
            pincode=item.get("pincode"),
            latitude=float(item["latitude"]),
            longitude=float(item["longitude"]),
            geohash=item.get("geohash"),
            ground_type=str(item.get("ground_type") or "other"),
            access_type=str(item.get("access_type") or "unknown"),
            access_verified=bool(item.get("access_verified", False)),
            surface_type=item.get("surface_type"),
            source_type=str(item.get("source_type") or "manual"),
            source_reference=item.get("source_reference"),
            verification_status=str(item.get("verification_status") or "pending"),
            image_url=item.get("image_url"),
            created_at=item.get("created_at"),
            updated_at=item.get("updated_at"),
        )
