"""OpenStreetMap Overpass adapter for cricket ground discovery (Section 6.1 & 6.2)."""
from __future__ import annotations

import uuid
from typing import Any

import httpx
from fastapi import status

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.providers.ground_discovery.base import GroundDiscoveryProvider
from app.utils.datetime_utils import to_utc_iso, utc_now
from app.utils.geohash import encode as geohash_encode

OVERPASS_URL = "https://overpass-api.de/api/interpreter"


def _classify_osm_ground_type(tags: dict[str, Any]) -> str | None:
    """Map OSM tags to ClearPlay ground_type; exclude generic parks without cricket evidence."""
    sport = str(tags.get("sport") or "").lower()
    leisure = str(tags.get("leisure") or "").lower()
    name = str(tags.get("name") or "").lower()
    has_cricket = "cricket" in sport or "cricket" in name

    if not has_cricket:
        return None
    if leisure == "stadium":
        return "stadium"
    if leisure in ("sports_centre", "sports_complex"):
        return "sports_complex"
    if leisure in ("pitch", "recreation_ground"):
        return "cricket_ground"
    return "cricket_ground"


class OsmOverpassProvider(GroundDiscoveryProvider):
    """Query OpenStreetMap Overpass API for cricket grounds without inferring access."""

    def __init__(self, settings: Settings | None = None, client: httpx.AsyncClient | None = None) -> None:
        self.settings = settings or get_settings()
        self._client = client

    async def discover(self, latitude: float, longitude: float, radius_km: float) -> list[dict[str, Any]]:
        radius_m = int(max(500, min(radius_km, self.settings.max_search_radius_km) * 1000))
        query = (
            f"[out:json][timeout:10];"
            f"("
            f'  nwr["sport"="cricket"](around:{radius_m},{latitude},{longitude});'
            f'  nwr["leisure"="stadium"]["name"~"[Cc]ricket"](around:{radius_m},{latitude},{longitude});'
            f");"
            f"out center tags;"
        )
        headers = {"User-Agent": f"{self.settings.app_name}/1.0"}

        try:
            if self._client is not None:
                resp = await self._client.post(OVERPASS_URL, data={"data": query}, headers=headers)
            else:
                async with httpx.AsyncClient(timeout=self.settings.provider_timeout_seconds) as client:
                    resp = await client.post(OVERPASS_URL, data={"data": query}, headers=headers)
        except httpx.TimeoutException as exc:
            raise AppError(
                code="PROVIDER_TIMEOUT",
                message="Ground discovery provider timed out.",
                status_code=status.HTTP_502_BAD_GATEWAY,
            ) from exc
        except httpx.HTTPError as exc:
            raise AppError(
                code="DATA_UNAVAILABLE",
                message="Ground discovery provider request failed.",
                status_code=status.HTTP_502_BAD_GATEWAY,
            ) from exc

        if resp.status_code == 429:
            raise AppError(
                code="RATE_LIMITED",
                message="Ground discovery provider rate-limited the request.",
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            )
        if resp.status_code >= 400:
            raise AppError(
                code="DATA_UNAVAILABLE",
                message="Ground discovery provider returned an error.",
                status_code=status.HTTP_502_BAD_GATEWAY,
            )

        payload = resp.json()
        now_iso = to_utc_iso(utc_now())
        results: list[dict[str, Any]] = []
        for el in payload.get("elements", []):
            tags = el.get("tags") or {}
            ground_type = _classify_osm_ground_type(tags)
            if not ground_type:
                continue

            center = el.get("center") or {}
            lat = el.get("lat", center.get("lat"))
            lon = el.get("lon", center.get("lon"))
            if lat is None or lon is None:
                continue

            name = (tags.get("name") or "").strip()
            if not name:
                continue

            lat_f, lon_f = float(lat), float(lon)
            osm_ref = f"osm:{el.get('type', 'node')}/{el.get('id')}"
            results.append(
                {
                    "ground_id": f"grd_{uuid.uuid4().hex[:12]}",
                    "ground_name": name,
                    "description": tags.get("description"),
                    "address": tags.get("addr:full") or tags.get("addr:street"),
                    "city": tags.get("addr:city"),
                    "state": tags.get("addr:state"),
                    "pincode": tags.get("addr:postcode"),
                    "latitude": round(lat_f, 6),
                    "longitude": round(lon_f, 6),
                    "geohash": geohash_encode(lat_f, lon_f, precision=6),
                    "ground_type": ground_type,
                    # Do not infer public/open access from a map pin (Section 1.6 & 6.2)
                    "access_type": "unknown",
                    "access_verified": False,
                    "surface_type": tags.get("surface"),
                    "source_type": "osm",
                    "source_reference": osm_ref,
                    "verification_status": "pending",
                    "created_at": now_iso,
                    "updated_at": now_iso,
                }
            )
        return results
