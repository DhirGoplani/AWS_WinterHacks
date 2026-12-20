"""Ground discovery, search, filtering, and detail retrieval service."""
from __future__ import annotations

import asyncio
import logging
import time
from typing import Any

from fastapi import status

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.providers.ground_discovery.base import GroundDiscoveryProvider
from app.providers.ground_discovery.osm import OsmOverpassProvider
from app.repositories.ground import GroundRepository
from app.schemas.ground import GroundDetail, GroundListData, GroundSummary
from app.services.geo import decode_cursor, deduplicate_grounds, encode_cursor
from app.utils.geohash import search_cells
from app.utils.haversine import haversine_km, validate_coordinates

logger = logging.getLogger(__name__)


class GroundService:
    """Business logic for searching, filtering, and retrieving cricket grounds."""

    def __init__(
        self,
        ground_repo: GroundRepository | None = None,
        discovery_provider: GroundDiscoveryProvider | None = None,
        settings: Settings | None = None,
        osm_cache_ttl_seconds: int = 600,
    ) -> None:
        self.settings = settings or get_settings()
        self.ground_repo = ground_repo or GroundRepository(settings=self.settings)
        if discovery_provider is not None:
            self.discovery_provider: GroundDiscoveryProvider | None = discovery_provider
        elif getattr(self.ground_repo, "_table", None) is None:
            self.discovery_provider = OsmOverpassProvider(settings=self.settings)
        else:
            self.discovery_provider = None
        self._osm_cache_ttl_seconds = osm_cache_ttl_seconds
        # key -> (cached_at, center_lat, center_lon, radius_km, items)
        self._osm_region_cache: dict[
            tuple[float, float, float], tuple[float, float, float, float, list[dict[str, Any]]]
        ] = {}
        # key -> (center_lat, center_lon, radius_km, task)
        self._inflight_discovery: dict[
            tuple[float, float, float], tuple[float, float, float, asyncio.Task[list[dict[str, Any]]]]
        ] = {}
        self._discovered_by_id: dict[str, dict[str, Any]] = {}
        self._persisted_ids: set[str] = set()
        self._background_tasks: set[asyncio.Task[Any]] = set()

    def _find_covering_region_cache(
        self, latitude: float, longitude: float, radius_km: float, now: float
    ) -> list[dict[str, Any]] | None:
        expired: list[tuple[float, float, float]] = []
        match: list[dict[str, Any]] | None = None
        for key, (cached_at, c_lat, c_lon, c_radius, items) in self._osm_region_cache.items():
            if (now - cached_at) >= self._osm_cache_ttl_seconds:
                expired.append(key)
                continue
            if match is None and (haversine_km(c_lat, c_lon, latitude, longitude) + radius_km) <= (c_radius + 0.05):
                match = list(items)
        for key in expired:
            self._osm_region_cache.pop(key, None)
        return match

    def _find_covering_inflight(
        self, latitude: float, longitude: float, radius_km: float
    ) -> asyncio.Task[list[dict[str, Any]]] | None:
        for i_lat, i_lon, i_radius, task in self._inflight_discovery.values():
            if not task.done() and (haversine_km(i_lat, i_lon, latitude, longitude) + radius_km) <= (i_radius + 0.05):
                return task
        return None

    async def _discover_osm(self, latitude: float, longitude: float, radius_km: float) -> list[dict[str, Any]]:
        if self.discovery_provider is None:
            return []

        now = time.monotonic()
        cached_items = self._find_covering_region_cache(latitude, longitude, radius_km, now)
        if cached_items is not None:
            return cached_items

        inflight_task = self._find_covering_inflight(latitude, longitude, radius_km)
        if inflight_task is not None:
            try:
                return list(await inflight_task)
            except Exception as exc:
                logger.warning("OSM ground discovery failed (radius_km=%s): %s", radius_km, exc)
                return []

        # Live Overpass queries take nearly the same time for 20 km as 10 km;
        # prefetching at least 20 km makes nearby pin drags and radius reductions instant.
        is_live_osm = (
            isinstance(self.discovery_provider, OsmOverpassProvider)
            and getattr(self.discovery_provider, "_client", None) is None
        )
        fetch_radius = (
            min(float(self.settings.max_search_radius_km), max(float(radius_km), 20.0))
            if is_live_osm
            else float(radius_km)
        )
        key = (round(latitude, 2), round(longitude, 2), round(fetch_radius, 1))
        task = asyncio.create_task(self.discovery_provider.discover(latitude, longitude, fetch_radius))
        self._inflight_discovery[key] = (latitude, longitude, fetch_radius, task)

        try:
            items = await task
        except Exception as exc:
            logger.warning("OSM ground discovery failed (radius_km=%s): %s", fetch_radius, exc)
            return []
        finally:
            entry = self._inflight_discovery.get(key)
            if entry is not None and entry[3] is task:
                self._inflight_discovery.pop(key, None)

        self._osm_region_cache[key] = (time.monotonic(), latitude, longitude, fetch_radius, list(items))
        for item in items:
            gid = str(item.get("ground_id") or "")
            if gid:
                self._discovered_by_id[gid] = item
        return list(items)

    async def _persist_new_grounds(
        self, osm_items: list[dict[str, Any]], existing_items: list[dict[str, Any]]
    ) -> None:
        if getattr(self.ground_repo, "_table", None) is not None or not osm_items:
            return

        existing_ids = {str(g.get("ground_id")) for g in existing_items if g.get("ground_id")}
        existing_refs = {str(g.get("source_reference")) for g in existing_items if g.get("source_reference")}

        to_save: list[dict[str, Any]] = []
        for item in osm_items:
            gid = str(item.get("ground_id") or "")
            ref = str(item.get("source_reference") or "")
            if not gid or gid in existing_ids or gid in self._persisted_ids:
                continue
            if ref and ref in existing_refs:
                continue
            to_save.append(item)

        if not to_save:
            return

        async def _save_one(ground: dict[str, Any]) -> None:
            try:
                await self.ground_repo.put_ground(ground, invalidate=False)
                self._persisted_ids.add(str(ground["ground_id"]))
            except Exception as exc:
                logger.debug("Skipping DynamoDB persist for ground %s: %s", ground.get("ground_id"), exc)

        await asyncio.gather(*(_save_one(g) for g in to_save[:30]))
        self.ground_repo.invalidate_cache()

    async def discover_candidates(
        self, latitude: float, longitude: float, radius_km: float
    ) -> list[dict[str, Any]]:
        """Combine DynamoDB grounds with live OSM ground discovery, deduplicated."""
        cells = search_cells(latitude, longitude, radius_km)
        db_candidates, osm_candidates = await asyncio.gather(
            self.ground_repo.list_by_geohash_prefixes(cells),
            self._discover_osm(latitude, longitude, radius_km),
        )
        if osm_candidates and getattr(self.ground_repo, "_table", None) is None:
            task = asyncio.create_task(self._persist_new_grounds(osm_candidates, db_candidates))
            self._background_tasks.add(task)
            task.add_done_callback(self._background_tasks.discard)
        return deduplicate_grounds([*db_candidates, *osm_candidates])

    async def get_ground_raw(self, ground_id: str) -> dict[str, Any] | None:
        item = await self.ground_repo.get_by_id(ground_id)
        if item is not None:
            return item
        return self._discovered_by_id.get(ground_id)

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

        deduped = await self.discover_candidates(lat, lon, effective_radius)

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
        item = await self.get_ground_raw(ground_id)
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
