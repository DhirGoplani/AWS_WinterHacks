# ClearPlay Backend (FastAPI)

Modular monolith REST API for **ClearPlay — Clear Air Window** (`Python + FastAPI + Boto3 + DynamoDB`).
Recommends practical cricket grounds across India using real-time CPCB air-quality station evidence, reading freshness, multi-station agreement, ground access verification, and current weather context—without fabricating missing values or hiding uncertainty.

---

## Project Structure

```text
backend/
├── app/
│   ├── main.py                              # FastAPI app factory, CORS, X-Request-ID middleware
│   ├── api/
│   │   ├── router.py                        # Aggregates all v1 routers under /api/v1
│   │   └── v1/
│   │       ├── health.py                    # GET /health, GET /health/dependencies
│   │       ├── locations.py                 # GET /locations/search (geocoding)
│   │       ├── grounds.py                   # GET /grounds, GET /grounds/{ground_id}
│   │       ├── stations.py                  # GET /stations/nearby, /{station_id}, /{station_id}/history
│   │       ├── environment.py               # GET /grounds/{ground_id}/stations, /environment
│   │       ├── recommendations.py           # GET /recommendations, /recommendations/{ground_id}
│   │       ├── analytics.py                 # GET /analytics/aqi/{hourly,trends}, /analytics/coverage
│   │       └── admin.py                     # Protected POST/PATCH/GET /admin/grounds*
│   ├── core/
│   │   ├── config.py                        # Pydantic Settings + load_dotenv for boto3
│   │   ├── logging.py                       # Structured JSON logger with request_id context
│   │   ├── exceptions.py                    # AppError & global JSON {error} handlers
│   │   └── dependencies.py                  # Settings, request_id, X-Admin-Key guard
│   ├── schemas/
│   │   ├── common.py                        # ApiResponse {data, meta}, ErrorResponse, Health schemas
│   │   ├── location.py                      # LocationResult, LocationSearchData
│   │   ├── ground.py                        # GroundSummary, GroundDetail, Admin create/update schemas
│   │   ├── station.py                       # PollutantsPayload, NearbyStationItem, StationDetail, History
│   │   ├── environment.py                   # GroundStationEvidence, AqiAssessment, WeatherAssessment
│   │   ├── recommendation.py                # Confidence, Assessment, Ranking, Recommendation items
│   │   └── analytics.py                     # HourlyAqiData, AqiTrendsData, CoverageData
│   ├── repositories/
│   │   ├── dynamodb.py                      # Boto3 resource/client cache, Decimal<->native, run_ddb()
│   │   ├── ground.py                        # `grounds` table CRUD, GSI queries (geohash + pending), 120s per-cell cache
│   │   ├── mapping.py                       # `ground_station_mapping` query & batch writes
│   │   ├── station.py                       # `aqi_stations` read & lat/lon normalization (15m cache)
│   │   ├── aqi.py                           # `aqi_readings` latest/history queries + strict TTL filter
│   │   └── weather.py                       # `meteo_hourly` & `meteo_locations` queries + TTL filter
│   ├── services/
│   │   ├── location.py                      # Nominatim (India) geocoding + cache + retry/timeout
│   │   ├── geo.py                           # Base64 pagination cursors & ground deduplication
│   │   ├── ground.py                        # 3x3 geohash search, Haversine filtering, pagination
│   │   ├── station.py                       # Nearby stations, latest reading, 7-day history
│   │   ├── freshness.py                     # Observation age -> fresh/aging/stale/very_stale/unknown
│   │   ├── aqi.py                           # Official Indian CPCB NAQI breakpoints & sub-indices
│   │   ├── confidence.py                    # 0-100 confidence score + MAD multi-station agreement
│   │   ├── weather.py                       # Current weather wrapper with graceful unavailability
│   │   ├── environment.py                   # Ground-to-station matching + AQI/weather assembly
│   │   ├── recommendation.py                # Pure ranking engine + RecommendationService orchestrator
│   │   └── analytics.py                     # Observed hourly buckets, trend summaries, coverage stats
│   ├── providers/
│   │   ├── ground_discovery/
│   │   │   ├── base.py                      # GroundDiscoveryProvider interface
│   │   │   └── osm.py                       # OpenStreetMap Overpass cricket-ground adapter
│   │   └── weather/
│   │       ├── base.py                      # WeatherProvider interface
│   │       └── configured_provider.py       # Open-Meteo current weather adapter (10m cell cache)
│   └── utils/
│       ├── datetime_utils.py                # UTC ISO-8601 parsing, reading age, clock-skew checks
│       ├── haversine.py                     # Great-circle distance (R=6371 km) & coordinate bounds
│       └── geohash.py                       # Base32 geohash encode/decode & 8-neighbour grid
├── scripts/
│   ├── create_tables.py                     # Creates `grounds` and `ground_station_mapping` in AWS
│   └── seed_grounds.py                      # Seeds sample/demo grounds & maps nearest stations
├── tests/
│   ├── test_step1_foundation.py             # Decimal, timestamps, envelopes, health, admin guard
│   ├── test_step2_read_apis.py              # Haversine, geohash boundaries, TTL, OSM, read APIs
│   ├── test_step3_recommendation_engine.py  # CPCB AQI, confidence, agreement, ranking, demo contrast
│   ├── test_step4_recommendation_apis.py    # /stations, /environment, weather outage, /recommendations
│   └── test_step5_analytics_admin.py        # /history, /analytics/*, admin auth & CRUD
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

---

## Backend Architecture

ClearPlay is built as a **4-layer modular monolith** separated from the scheduled AWS data-collection pipeline:

| Layer | Package | Responsibility |
| :--- | :--- | :--- |
| **1. API / Routes** | `app/api/v1/` | Validate query/path/header inputs, enforce `X-Admin-Key` on admin routes, delegate to services, return `{data, meta}` envelopes. |
| **2. Services & Engine** | `app/services/` | All domain logic: coordinate/duration validation, 3×3 geohash lookup, Haversine filtering, deduplication, freshness classification, CPCB NAQI calculation, confidence/agreement scoring, ranking, and explainability. |
| **3. Providers** | `app/providers/` | External HTTP adapters (`Nominatim` geocoding, `OSM Overpass` ground discovery, `Open-Meteo` current weather) with bounded timeouts, retries, caching, and explicit error mapping. |
| **4. Repositories** | `app/repositories/` | Isolate all `boto3` DynamoDB calls off the event loop via `run_ddb()`, convert `Decimal` ↔ `int`/`float`, handle pagination, and enforce `ttl > current_epoch` at read time. |

### System Architecture & Data Flow Diagram

```mermaid
flowchart TD
    subgraph AWS_Ingest["AWS Scheduled Data Ingestion (ap-southeast-2)"]
        CPCB["data.gov.in CPCB Feed"] -->|"Every 30m (EventBridge)"| AQILambda["aqi-collector Lambda"]
        OMIngest["Open-Meteo AQ + Forecast"] -->|"Every 1h (EventBridge)"| MeteoLambda["meteo-collector Lambda"]
        AQILambda --> DDB_AQI[("DynamoDB: aqi_stations, aqi_readings (7d TTL)")]
        MeteoLambda --> DDB_METEO[("DynamoDB: meteo_locations, meteo_hourly, meteo_daily (7d TTL)")]
    end

    Client["React SPA / Swagger / Client"] -->|"HTTPS REST (/api/v1/*)"| MW["FastAPI Middleware (main.py)\nX-Request-ID • JSON Logging • CORS • Global Error Handler"]
    MW --> Routes["Layer 1: API Routes (app/api/v1/*)\nhealth, locations, grounds, stations, environment, recommendations, analytics, admin"]

    Routes --> Services["Layer 2: Services & Pure Engine (app/services/*)\nLocationService • GroundService • StationService\nEnvironmentService • RecommendationEngine • AnalyticsService"]

    Services -->|"External HTTP"| Providers["Layer 3A: Providers (app/providers/*)\nNominatim • OSM Overpass • Open-Meteo Current"]
    Services -->|"Async threadpool run_ddb()"| Repos["Layer 3B: Repositories (app/repositories/*)\nground • mapping • station • aqi • weather"]

    Repos --> DDB_AQI
    Repos --> DDB_METEO
    Repos --> DDB_GROUNDS[("DynamoDB: grounds, ground_station_mapping (No TTL)")]
```

### Recommendation & Evidence Engine Flowchart

```mermaid
flowchart TD
    Req["GET /api/v1/recommendations\n(lat, lon, radius_km, duration_minutes)"] --> Val["Validate coords [-90..90, -180..180]\nValidate duration [15..360] & radius (0..50]"]
    Val -->|"Invalid"| Err400["400 INVALID_COORDINATES / INVALID_DURATION"]
    Val -->|"Valid"| Geo["Compute 3x3 Geohash Cells\nQuery grounds + Deduplicate + Haversine Filter"]

    Geo --> Elig{"Eligible?\n(valid coords & not rejected)"}
    Elig -->|"No"| Excl["Increment excluded_count"]
    Elig -->|"Yes"| Match["Fetch up to 5 nearest stations\n(ground_station_mapping or spatial fallback)\n+ Fetch current weather (rounded cell cache)"]

    Match --> Fresh["Compute Reading Age from ts_iso\nClassify: fresh | aging | stale | very_stale | unknown"]
    Match --> CPCB["Compute Official CPCB NAQI\n(PM2.5, PM10, NO2, O3, SO2, NH3)\nKeep missing pollutants as null"]
    Match --> WxCheck{"Weather Available?"}
    WxCheck -->|"Yes"| WxOK["Attach temp, humidity, wind, condition"]
    WxCheck -->|"No / Timeout"| WxDown["status = 'unavailable'\nAdd 'Weather unavailable' warning\n(Keep valid AQI intact)"]

    Fresh --> Conf["Confidence (0-100)\n0.35*Freshness + 0.30*Distance\n+ 0.20*MAD_Agreement + 0.15*Completeness\n(Agreement=null if <2 stations; cap <=49 if very_stale/very_distant)"]
    CPCB --> Conf

    Conf --> Status["Assign Assessment Status\nrecommended_option | caution |\ninsufficient_data | restricted_access | not_assessed"]
    WxOK --> Status
    WxDown --> Status

    Status --> Rank["Compute Ranking Score\n0.30*Proximity + 0.25*Access + 0.25*Env + 0.20*Confidence\n+ Generate backend reasons, warnings & practice notice"]
    Rank --> Resp["Return 200 {data, meta}"]
```

---

## Backend Workflow

### 1. Request Lifecycle & Error Handling
1. Every incoming HTTP request enters `attach_request_id` in `app/main.py`, which reads `X-Request-ID` (or generates a UUID), binds it to structured JSON logs (`app/core/logging.py`), and attaches it to response headers and `meta.request_id`.
2. Routes in `app/api/v1/` stay thin: they validate query/path/body parameters with Pydantic and delegate directly to services.
3. Exceptions raised as `AppError` (or validation/HTTP errors) are formatted by `app/core/exceptions.py` into:
   ```json
   {
     "error": {
       "code": "INVALID_COORDINATES",
       "message": "Latitude must be between -90 and 90.",
       "details": {},
       "request_id": "uuid"
     }
   }
   ```
   Stack traces, AWS keys, and provider secrets are never returned or logged.

### 2. Location Search & Ground Discovery Workflow
1. **Geocoding (`GET /locations/search`):** `LocationService` queries OpenStreetMap Nominatim (`countrycodes=in`, cached 10 min) with bounded timeout/retries. If the provider times out or rate-limits, it raises `PROVIDER_TIMEOUT` (`502`) or `RATE_LIMITED` (`429`) instead of fabricating coordinates.
2. **Spatial Candidate Lookup (`GET /grounds`):** `GroundService` generates a 3×3 geohash grid (`search_cells`) at radius-appropriate precision so grounds across cell borders are always included.
3. **Deduplication & Filtering:** `deduplicate_grounds` removes duplicates by `source_reference` or normalized name + <150 m proximity, excludes `rejected` records, filters by `ground_type`/`access_type`/`verification_status`, sorts by exact `haversine_km`, and paginates with a base64 `next_cursor`.

### 3. Station Matching, Freshness & CPCB AQI Workflow
1. **Station Lookup:** `EnvironmentService` reads up to `MAX_STATIONS_PER_GROUND=5` precomputed rows from `ground_station_mapping` (falling back to `StationRepository.list_all()` within `STATION_MATCH_RADIUS_KM=10` km if unmapped).
2. **TTL Enforcement:** `AqiRepository` queries `aqi_readings` in descending `ts_iso` order and filters out any item whose `ttl <= current_epoch` (since DynamoDB TTL deletion is asynchronous).
3. **Freshness & Skew Detection:** `compute_reading_age_minutes` computes age strictly from `ts_iso` (observation time, not ingestion time), flagging malformed or future-skewed timestamps (>120 s) as `unknown`.
4. **CPCB NAQI Calculation:** `calculate_cpcb_aqi` applies official Indian CPCB breakpoints (`Good` 0–50, `Satisfactory` 51–100, `Moderate` 101–200, `Poor` 201–300, `Very Poor` 301–400, `Severe` 401–500). Missing pollutants remain `null`, PM2.5/PM10 are preserved separately, and partial-pollutant caveats are added when `< 3` pollutants are reported.
5. **Weather Resilience:** `WeatherService` queries `OpenMeteoWeatherProvider` (cached 10 min per rounded coordinate). If Open-Meteo is down, it returns `status="unavailable"` and adds `"Weather unavailable"` without erasing valid AQI.

### 4. Confidence, Ranking & Explainability Workflow
1. **Primary Station Selection:** Picks the best nearby station by `(freshness_rank, distance_km)`—never distance alone.
2. **Multi-Station Agreement:** Compares independent stations within 90 minutes using normalized MAD spread (`mad / max(median, 25.0)`), deduplicating identical pollutant vectors. If `< 2` comparable stations exist, `station_agreement_score` is `null` (never inflated to `100`).
3. **Evidence Confidence (0–100):**
   `0.35 * freshness_score + 0.30 * distance_score + 0.20 * agreement + 0.15 * completeness`
   Levels: `high` (80–100), `medium` (55–79), `low` (30–54), `insufficient` (<30 or no valid observation). `very_stale` (>3h) or `very_distant` (>10 km) evidence is capped at `low` (≤49).
4. **Assessment Status & Ranking:**
   * `restricted_access` for `private`/`restricted` grounds (score capped at ≤35.0)
   * `not_assessed` / `insufficient_data` when stations are missing or confidence is `insufficient` (score capped at ≤40.0)
   * `caution` when AQI > 100, confidence is `low`, access is `unknown`, freshness is `stale`/`very_stale`, or precipitation ≥ 1.0 mm
   * `recommended_option` when practical criteria and evidence quality pass without blocking caveats
   * Every response attaches `duration_minutes` (15–360), the practice-change notice, and backend-generated `reasons` and `warnings`.

---

## API Endpoint Catalogue (Base Path: `/api/v1`)

| Method | Endpoint | Purpose | Auth |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | API process health | Public |
| `GET` | `/health/dependencies` | DynamoDB, AQI data, and weather provider status | Public |
| `GET` | `/locations/search` | City, locality, campus, or address geocoding (India) | Public |
| `GET` | `/grounds` | Nearby ground search with filters & cursor pagination | Public |
| `GET` | `/grounds/{ground_id}` | Single ground detail (`404` if missing) | Public |
| `GET` | `/grounds/{ground_id}/stations` | Nearby station evidence, distance, age, freshness | Public |
| `GET` | `/grounds/{ground_id}/environment` | Current CPCB AQI, pollutants, weather, warnings | Public |
| `GET` | `/stations/nearby` | Stations near coordinates with latest reading age | Public |
| `GET` | `/stations/{station_id}` | Station metadata and latest reading | Public |
| `GET` | `/stations/{station_id}/history` | Chronological observations (7-day window, paginated) | Public |
| `GET` | `/recommendations` | Ranked ground recommendations for location & duration | Public |
| `GET` | `/recommendations/{ground_id}` | Detailed single-ground assessment & candidate stations | Public |
| `GET` | `/analytics/aqi/hourly` | Observed hourly series (no interpolation) | Public |
| `GET` | `/analytics/aqi/trends` | Min/max/avg trend summary over retained window | Public |
| `GET` | `/analytics/coverage` | Fresh/stale/missing station coverage breakdown | Public |
| `POST` | `/admin/grounds` | Create ground & compute nearby station mappings | `X-Admin-Key` |
| `GET` | `/admin/grounds/pending` | List pending ground candidates | `X-Admin-Key` |
| `PATCH` | `/admin/grounds/{ground_id}` | Verify or update ground metadata/access | `X-Admin-Key` |
| `POST` | `/admin/grounds/discover` | Preview cricket ground candidates from OSM Overpass | `X-Admin-Key` |

Interactive OpenAPI / Swagger docs are served automatically at **`http://localhost:8000/docs`**.

---

## Setup, Seeding, Running & Testing

```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/macOS:
# source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env
```

Set `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY` (or use an IAM role in AWS), and `ADMIN_API_KEY` in `backend/.env`.

### Create DynamoDB Tables & Seed Sample Grounds

```bash
python scripts/create_tables.py
python scripts/seed_grounds.py
```

If the `grounds` table already exists, add the GSIs and backfill `geohash_prefix` once:

```bash
python scripts/add_ground_indexes.py
```

The API role needs `dynamodb:Query` on `table/grounds` **and** `table/grounds/index/*`.

### Run API Server

```bash
uvicorn app.main:app --reload --port 8000 --no-access-log
```

`--no-access-log` keeps uvicorn from logging request query strings (which contain user
coordinates); the app logs `METHOD /path -> status` itself. In production also disable
ALB/CloudFront access logging, or accept that they will only see coordinates rounded to
3 decimals by the frontend.

### Run Test Suite (22 Tests)

```bash
pytest -v
```
