"""OpenStreetMap Overpass adapter for cricket ground discovery (Section 6.1 & 6.2)."""
from __future__ import annotations

import asyncio
import math
from typing import Any

import httpx
from fastapi import status

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.providers.ground_discovery.base import GroundDiscoveryProvider
from app.utils.datetime_utils import to_utc_iso, utc_now
from app.utils.geohash import encode as geohash_encode

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
OVERPASS_URLS = (OVERPASS_URL,)
NOMINATIM_SEARCH_URL = "https://nominatim.openstreetmap.org/search"
_EXCLUDED_NOMINATIM_CATEGORIES = {"shop", "highway", "railway", "boundary", "place"}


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
        self._shared_client: httpx.AsyncClient | None = None

    def _get_client(self, timeout_sec: float) -> httpx.AsyncClient:
        if self._client is not None:
            return self._client
        if self._shared_client is None or self._shared_client.is_closed:
            self._shared_client = httpx.AsyncClient(
                timeout=timeout_sec,
                limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
            )
        return self._shared_client

    async def _discover_nominatim_fallback(
        self, latitude: float, longitude: float, radius_km: float, headers: dict[str, str]
    ) -> list[dict[str, Any]]:
        d_lat = radius_km / 111.0
        cos_lat = max(0.2, abs(math.cos(math.radians(latitude))))
        d_lon = radius_km / (111.0 * cos_lat)
        viewbox = f"{longitude - d_lon:.4f},{latitude + d_lat:.4f},{longitude + d_lon:.4f},{latitude - d_lat:.4f}"
        now_iso = to_utc_iso(utc_now())
        client = self._get_client(3.5)

        async def _fetch_term(term: str) -> list[dict[str, Any]]:
            try:
                resp = await client.get(
                    NOMINATIM_SEARCH_URL,
                    params={
                        "q": term,
                        "format": "jsonv2",
                        "addressdetails": 1,
                        "limit": 25,
                        "viewbox": viewbox,
                        "bounded": 1,
                    },
                    headers=headers,
                    timeout=3.5,
                )
                if resp.status_code != 200:
                    return []
                data = resp.json()
                return data if isinstance(data, list) else []
            except (httpx.HTTPError, ValueError):
                return []

        batches = await asyncio.gather(
            _fetch_term("cricket ground"),
            _fetch_term("cricket stadium"),
        )

        results: list[dict[str, Any]] = []
        seen_ids: set[str] = set()
        for batch in batches:
            for item in batch:
                osm_type = str(item.get("osm_type") or "node")
                osm_id = str(item.get("osm_id") or item.get("place_id") or "")
                raw_name = str(item.get("name") or "").strip()
                if not osm_id or not raw_name:
                    continue
                category = str(item.get("category") or "").lower()
                if category in _EXCLUDED_NOMINATIM_CATEGORIES:
                    continue
                gid = f"grd_osm_{osm_type}_{osm_id}"
                if gid in seen_ids:
                    continue
                seen_ids.add(gid)
                lat_f, lon_f = float(item["lat"]), float(item["lon"])
                addr = item.get("address") or {}
                locality = (
                    addr.get("neighbourhood")
                    or addr.get("suburb")
                    or addr.get("city_district")
                    or addr.get("town")
                )
                name = (
                    f"{raw_name} ({locality})"
                    if raw_name.lower() in ("cricket ground", "cricket pitch") and locality
                    else raw_name
                )
                g_type = (
                    "stadium"
                    if "stadium" in str(item.get("type") or "").lower() or "stadium" in name.lower()
                    else "cricket_ground"
                )
                results.append(
                    {
                        "ground_id": gid,
                        "ground_name": name,
                        "description": None,
                        "address": item.get("display_name"),
                        "city": addr.get("city") or addr.get("town") or addr.get("village") or addr.get("state_district"),
                        "state": addr.get("state"),
                        "pincode": addr.get("postcode"),
                        "latitude": round(lat_f, 6),
                        "longitude": round(lon_f, 6),
                        "geohash": geohash_encode(lat_f, lon_f, precision=6),
                        "ground_type": g_type,
                        "access_type": "unknown",
                        "access_verified": False,
                        "surface_type": None,
                        "source_type": "osm",
                        "source_reference": f"osm:{osm_type}/{osm_id}",
                        "verification_status": "pending",
                        "created_at": now_iso,
                        "updated_at": now_iso,
                    }
                )
        return results

    async def discover(self, latitude: float, longitude: float, radius_km: float) -> list[dict[str, Any]]:
        radius_m = int(max(500, min(radius_km, self.settings.max_search_radius_km) * 1000))
        query = (
            f"[out:json][timeout:3];"
            f"("
            f'  nwr["sport"="cricket"](around:{radius_m},{latitude},{longitude});'
            f'  nwr["leisure"="stadium"]["name"~"[Cc]ricket"](around:{radius_m},{latitude},{longitude});'
            f");"
            f"out center tags;"
        )
        headers = {"User-Agent": f"{self.settings.app_name}/1.0"}
        timeout_sec = min(max(self.settings.provider_timeout_seconds, 3.0), 4.0)
        urls = (OVERPASS_URL,) if self._client is not None else OVERPASS_URLS
        client = self._get_client(timeout_sec)

        payload: dict[str, Any] | None = None
        last_error: AppError | None = None

        for url in urls:
            try:
                resp = await client.post(url, data={"data": query}, headers=headers, timeout=timeout_sec)
            except httpx.TimeoutException as exc:
                last_error = AppError(
                    code="PROVIDER_TIMEOUT",
                    message="Ground discovery provider timed out.",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                )
                if self._client is not None:
                    raise last_error from exc
                continue
            except httpx.HTTPError as exc:
                last_error = AppError(
                    code="DATA_UNAVAILABLE",
                    message="Ground discovery provider request failed.",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                )
                if self._client is not None:
                    raise last_error from exc
                continue

            if resp.status_code == 429:
                last_error = AppError(
                    code="RATE_LIMITED",
                    message="Ground discovery provider rate-limited the request.",
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                )
                if self._client is not None:
                    raise last_error
                continue
            if resp.status_code >= 400:
                last_error = AppError(
                    code="DATA_UNAVAILABLE",
                    message="Ground discovery provider returned an error.",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                )
                if self._client is not None:
                    raise last_error
                continue

            try:
                payload = resp.json()
            except ValueError as exc:
                last_error = AppError(
                    code="DATA_UNAVAILABLE",
                    message="Ground discovery provider returned invalid JSON.",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                )
                if self._client is not None:
                    raise last_error from exc
                continue
            if not isinstance(payload, dict):
                continue
            break

        if payload is None:
            if self._client is not None and last_error is not None:
                raise last_error
            fallback = await self._discover_nominatim_fallback(latitude, longitude, radius_km, headers)
            if fallback:
                return fallback
            if last_error is not None:
                raise last_error
            return []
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

            name = (tags.get("name") or tags.get("official_name") or tags.get("alt_name") or "").strip()
            if not name:
                continue

            lat_f, lon_f = float(lat), float(lon)
            el_type = str(el.get("type", "node"))
            el_id = str(el.get("id"))
            osm_ref = f"osm:{el_type}/{el_id}"
            address = (
                tags.get("addr:full")
                or ", ".join(
                    p
                    for p in (
                        tags.get("addr:street"),
                        tags.get("addr:suburb"),
                        tags.get("addr:neighbourhood"),
                        tags.get("addr:district"),
                    )
                    if p
                )
                or None
            )
            city = (
                tags.get("addr:city")
                or tags.get("addr:town")
                or tags.get("addr:village")
                or tags.get("addr:district")
                or None
            )
            results.append(
                {
                    "ground_id": f"grd_osm_{el_type}_{el_id}",
                    "ground_name": name,
                    "description": tags.get("description"),
                    "address": address,
                    "city": city,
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
