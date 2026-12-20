"""Location geocoding service backed by a configured geocoder (Section 5.5 C & 2.2)."""
from __future__ import annotations

import difflib
import time
from typing import Any

import httpx
from fastapi import status

from app.core.config import Settings, get_settings
from app.core.exceptions import AppError
from app.schemas.location import LocationResult

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
OPEN_METEO_GEOCODING_URL = "https://geocoding-api.open-meteo.com/v1/search"

_INDIAN_CITY_ALIASES: dict[str, str] = {
    "ahemdabad": "Ahmedabad",
    "ahmadabad": "Ahmedabad",
    "ahemadabad": "Ahmedabad",
    "banglore": "Bengaluru",
    "bangalore": "Bengaluru",
    "bombay": "Mumbai",
    "calcutta": "Kolkata",
    "dilli": "Delhi",
    "new dilli": "New Delhi",
    "poona": "Pune",
    "gurgaon": "Gurugram",
    "baroda": "Vadodara",
    "banaras": "Varanasi",
    "madras": "Chennai",
    "trivandrum": "Thiruvananthapuram",
    "cochin": "Kochi",
    "vizag": "Visakhapatnam",
    "indor": "Indore",
    "hydrabad": "Hyderabad",
}

_MAJOR_INDIAN_CITIES: tuple[str, ...] = (
    "Ahmedabad",
    "Bengaluru",
    "Bhopal",
    "Bhubaneswar",
    "Chandigarh",
    "Chennai",
    "Coimbatore",
    "Dehradun",
    "Delhi",
    "Faridabad",
    "Ghaziabad",
    "Gurugram",
    "Guwahati",
    "Hyderabad",
    "Indore",
    "Jaipur",
    "Jodhpur",
    "Kanpur",
    "Kochi",
    "Kolkata",
    "Lucknow",
    "Ludhiana",
    "Madurai",
    "Mumbai",
    "Mysuru",
    "Nagpur",
    "Nashik",
    "Navi Mumbai",
    "New Delhi",
    "Noida",
    "Patna",
    "Pune",
    "Raipur",
    "Rajkot",
    "Ranchi",
    "Surat",
    "Thane",
    "Thiruvananthapuram",
    "Udaipur",
    "Vadodara",
    "Varanasi",
    "Vijayawada",
    "Visakhapatnam",
)


def _correct_indian_city_typo(query: str) -> str:
    """Normalize common aliases or close single-city typos before geocoding."""
    norm = " ".join(query.strip().lower().split())
    if norm in _INDIAN_CITY_ALIASES:
        return _INDIAN_CITY_ALIASES[norm]
    if " " not in norm and len(norm) >= 4:
        lower_map = {c.lower(): c for c in _MAJOR_INDIAN_CITIES}
        if norm in lower_map:
            return query
        matches = difflib.get_close_matches(norm, list(lower_map.keys()), n=1, cutoff=0.78)
        if matches:
            return lower_map[matches[0]]
    return query


class LocationService:
    """Resolve Indian cities, localities, campuses, and addresses without inventing coords."""

    def __init__(
        self,
        settings: Settings | None = None,
        client: httpx.AsyncClient | None = None,
        cache_ttl_seconds: int = 600,
    ) -> None:
        self.settings = settings or get_settings()
        self._client = client
        self._cache_ttl_seconds = cache_ttl_seconds
        self._cache: dict[tuple[str, int], tuple[float, list[LocationResult]]] = {}

    async def search(self, query: str, limit: int = 5) -> list[LocationResult]:
        clean_q = query.strip()
        if len(clean_q) < 2:
            raise AppError(
                code="INVALID_QUERY",
                message="Location search query must be at least 2 characters.",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        bounded_limit = max(1, min(limit, 10))
        cache_key = (clean_q.lower(), bounded_limit)
        now = time.monotonic()
        if cache_key in self._cache:
            ts, cached = self._cache[cache_key]
            if (now - ts) < self._cache_ttl_seconds:
                return cached

        provider = (self.settings.geocoding_provider or "nominatim").lower()
        if provider != "nominatim":
            raise AppError(
                code="DATA_UNAVAILABLE",
                message="Configured geocoding provider is not supported.",
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            )

        effective_q = _correct_indian_city_typo(clean_q)
        try:
            raw_items = await self._query_nominatim(effective_q, bounded_limit)
        except AppError:
            if self._client is None:
                raw_items = await self._query_open_meteo_geocoding(effective_q, bounded_limit)
                if raw_items:
                    self._cache[cache_key] = (now, raw_items)
                    return raw_items
            raise

        has_non_boundary = any(
            item.get("category") != "boundary" and item.get("addresstype") not in ("state_district", "county")
            for item in raw_items
        )

        results: list[LocationResult] = []
        for item in raw_items:
            if has_non_boundary and (
                item.get("category") == "boundary"
                or item.get("addresstype") in ("state_district", "county")
            ):
                continue
            lat = item.get("lat")
            lon = item.get("lon")
            if lat is None or lon is None:
                continue
            addr = item.get("address") or {}
            city = addr.get("city") or addr.get("town") or addr.get("village") or addr.get("county")
            results.append(
                LocationResult(
                    label=item.get("display_name") or effective_q,
                    city=city,
                    state=addr.get("state"),
                    country=addr.get("country"),
                    latitude=round(float(lat), 6),
                    longitude=round(float(lon), 6),
                    source="nominatim",
                )
            )

        if not results and self._client is None:
            results = await self._query_open_meteo_geocoding(effective_q, bounded_limit)

        self._cache[cache_key] = (now, results)
        return results

    async def _query_open_meteo_geocoding(self, query: str, limit: int) -> list[LocationResult]:
        params = {"name": query, "count": limit, "countryCode": "IN"}
        try:
            async with httpx.AsyncClient(timeout=self.settings.provider_timeout_seconds) as client:
                resp = await client.get(OPEN_METEO_GEOCODING_URL, params=params)
            if resp.status_code >= 400:
                return []
            items = (resp.json() or {}).get("results") or []
        except (httpx.HTTPError, ValueError):
            return []

        results: list[LocationResult] = []
        for item in items:
            lat = item.get("latitude")
            lon = item.get("longitude")
            if lat is None or lon is None:
                continue
            name = item.get("name") or query
            state = item.get("admin1")
            country = item.get("country") or "India"
            label = ", ".join(part for part in (name, state, country) if part)
            results.append(
                LocationResult(
                    label=label,
                    city=name,
                    state=state,
                    country=country,
                    latitude=round(float(lat), 6),
                    longitude=round(float(lon), 6),
                    source="open_meteo",
                )
            )
        return results

    async def _query_nominatim(self, query: str, limit: int) -> list[dict[str, Any]]:
        params = {
            "q": query,
            "format": "jsonv2",
            "addressdetails": 1,
            "countrycodes": "in",
            "limit": limit,
        }
        headers = {"User-Agent": f"{self.settings.app_name}/1.0 (clearplay-hackathon)"}

        last_exc: Exception | None = None
        for _attempt in range(self.settings.provider_max_retries + 1):
            try:
                if self._client is not None:
                    resp = await self._client.get(NOMINATIM_URL, params=params, headers=headers)
                else:
                    async with httpx.AsyncClient(timeout=self.settings.provider_timeout_seconds) as client:
                        resp = await client.get(NOMINATIM_URL, params=params, headers=headers)
            except httpx.TimeoutException as exc:
                last_exc = exc
                continue
            except httpx.HTTPError as exc:
                raise AppError(
                    code="DATA_UNAVAILABLE",
                    message="Geocoding provider request failed.",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                ) from exc

            if resp.status_code == 429:
                raise AppError(
                    code="RATE_LIMITED",
                    message="Geocoding provider rate-limited the request.",
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                )
            if resp.status_code >= 500:
                last_exc = RuntimeError(f"HTTP {resp.status_code}")
                continue
            if resp.status_code >= 400:
                raise AppError(
                    code="DATA_UNAVAILABLE",
                    message="Geocoding provider rejected the query.",
                    status_code=status.HTTP_502_BAD_GATEWAY,
                )
            data = resp.json()
            return data if isinstance(data, list) else []

        raise AppError(
            code="PROVIDER_TIMEOUT",
            message="Geocoding provider timed out. Please retry.",
            status_code=status.HTTP_502_BAD_GATEWAY,
        ) from last_exc
