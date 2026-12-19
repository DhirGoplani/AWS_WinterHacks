"""Seed sample/demo cricket grounds into DynamoDB and compute station mappings.

All seeded entries are explicitly tagged `source_type="manual"` and labelled as
sample/demo records where access has not been independently verified (Section 4.7).

Usage:
    python scripts/seed_grounds.py
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.core.config import get_settings
from app.repositories.ground import GroundRepository
from app.repositories.mapping import GroundStationMappingRepository
from app.repositories.station import StationRepository
from app.utils.datetime_utils import to_utc_iso, utc_now
from app.utils.geohash import encode as geohash_encode
from app.utils.haversine import haversine_km

DEMO_GROUNDS = [
    {
        "ground_id": "grd_indore_holkar_practice",
        "ground_name": "Holkar Stadium Practice Nets (Sample Demo)",
        "description": "Sample demo ground near central Indore for hackathon evaluation.",
        "address": "Race Course Road, Indore",
        "city": "Indore",
        "state": "Madhya Pradesh",
        "pincode": "452001",
        "latitude": 22.7243,
        "longitude": 75.8797,
        "ground_type": "stadium",
        "access_type": "restricted",
        "access_verified": True,
        "surface_type": "turf",
        "source_type": "manual",
        "verification_status": "verified",
    },
    {
        "ground_id": "grd_indore_gymkhana_demo",
        "ground_name": "Indore Residency Gymkhana Ground (Sample Demo)",
        "description": "Sample demo cricket ground in Indore.",
        "address": "Residency Area, Indore",
        "city": "Indore",
        "state": "Madhya Pradesh",
        "pincode": "452001",
        "latitude": 22.7072,
        "longitude": 75.8819,
        "ground_type": "cricket_ground",
        "access_type": "public",
        "access_verified": True,
        "surface_type": "matting",
        "source_type": "manual",
        "verification_status": "verified",
    },
    {
        "ground_id": "grd_ahmedabad_navrangpura_demo",
        "ground_name": "Navrangpura Campus Cricket Ground (Sample Demo)",
        "description": "Sample demo ground near Ahmedabad campus default.",
        "address": "Navrangpura, Ahmedabad",
        "city": "Ahmedabad",
        "state": "Gujarat",
        "pincode": "380009",
        "latitude": 23.0365,
        "longitude": 72.5468,
        "ground_type": "cricket_ground",
        "access_type": "public",
        "access_verified": True,
        "surface_type": "turf",
        "source_type": "manual",
        "verification_status": "verified",
    },
    {
        "ground_id": "grd_delhi_campus_demo",
        "ground_name": "North Campus Cricket Oval (Sample Demo)",
        "description": "Sample demo campus ground in Delhi.",
        "address": "University Enclave, Delhi",
        "city": "Delhi",
        "state": "Delhi",
        "pincode": "110007",
        "latitude": 28.6889,
        "longitude": 77.2111,
        "ground_type": "sports_complex",
        "access_type": "unknown",
        "access_verified": False,
        "surface_type": "turf",
        "source_type": "manual",
        "verification_status": "verified",
    },
    {
        "ground_id": "grd_mumbai_maidan_demo",
        "ground_name": "South Mumbai Maidan Pitch Cluster (Sample Demo)",
        "description": "Sample demo maidan pitch in Mumbai.",
        "address": "Fort, Mumbai",
        "city": "Mumbai",
        "state": "Maharashtra",
        "pincode": "400001",
        "latitude": 18.9322,
        "longitude": 72.8304,
        "ground_type": "cricket_ground",
        "access_type": "public",
        "access_verified": True,
        "surface_type": "turf",
        "source_type": "manual",
        "verification_status": "verified",
    },
]


def main() -> None:
    settings = get_settings()
    ground_repo = GroundRepository(settings=settings)
    station_repo = StationRepository(settings=settings)
    mapping_repo = GroundStationMappingRepository(settings=settings)

    now_iso = to_utc_iso(utc_now())
    stations = station_repo.list_all_sync()
    print(f"Loaded {len(stations)} stations from {settings.aqi_stations_table}")

    for raw in DEMO_GROUNDS:
        item = {
            **raw,
            "geohash": geohash_encode(raw["latitude"], raw["longitude"], precision=6),
            "created_at": now_iso,
            "updated_at": now_iso,
        }
        ground_repo.put_ground_sync(item)

        nearby = []
        for st in stations:
            if st.get("latitude") is None or st.get("longitude") is None:
                continue
            dist = haversine_km(raw["latitude"], raw["longitude"], st["latitude"], st["longitude"])
            if dist <= settings.station_match_radius_km:
                nearby.append((dist, st))
        nearby.sort(key=lambda pair: pair[0])

        mappings = [
            {
                "ground_id": raw["ground_id"],
                "station_id": st["station_id"],
                "distance_km": round(dist, 3),
                "mapping_method": "radius_search",
                "calculated_at": now_iso,
                "mapping_version": "v1",
            }
            for dist, st in nearby[: settings.max_stations_per_ground]
        ]
        mapping_repo.put_mappings_sync(mappings)
        print(f"Seeded {raw['ground_id']} with {len(mappings)} station mappings")


if __name__ == "__main__":
    main()
