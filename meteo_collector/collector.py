"""
Open-Meteo Air Quality & Weather collector (modelled hourly data + forecasts).

Local (SQLite):     python collector.py
AWS (DynamoDB):     Lambda handler = collector.lambda_handler, with STORE=dynamodb

What it does on every run:
  1. Loads target locations (from locations.json / LOCATIONS env, and/or existing
     stations in the CPCB collector DB when STATIONS_SOURCE is set).
  2. Batches coordinates to Open-Meteo's Air Quality API (raw pollutants only —
     never us_aqi / european_aqi, so CPCB AQI can be computed uniformly) and
     Weather Forecast API (temp, wind, humidity, precipitation, boundary-layer
     height, plus daily sunrise/sunset).
  3. Merges Air Quality + Weather by (location_id, ts_utc) and stores hourly rows
     (plus daily sunrise/sunset) in SQLite or DynamoDB.

Raw pollutant concentrations (µg/m³) are stored, not AQI, so your AQI engine can
apply the exact same CPCB sub-index function and station bias correction.
"""
import json
import logging
import os
import re
import sqlite3
import time
from datetime import datetime, timedelta, timezone
from decimal import Decimal

import requests

try:  # optional: load a local .env file when running on your machine
    from dotenv import load_dotenv

    load_dotenv()
except ImportError:
    pass

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("meteo_collector")
logging.getLogger("urllib3").setLevel(logging.ERROR)

# ---------------------------------------------------------------- config
AQ_URL = os.getenv("METEO_AQ_URL", "https://air-quality-api.open-meteo.com/v1/air-quality")
WEATHER_URL = os.getenv("METEO_WEATHER_URL", "https://api.open-meteo.com/v1/forecast")

PAST_DAYS = int(os.getenv("PAST_DAYS", "1"))          # past 24h for bias correction & actuals
FORECAST_DAYS = int(os.getenv("FORECAST_DAYS", "2"))  # next 48h (covers 24h window + margin)
BATCH_SIZE = int(os.getenv("BATCH_SIZE", "25"))       # coordinates per HTTP request
TIMEOUT = (10, int(os.getenv("READ_TIMEOUT", "60")))  # (connect, read) seconds
MAX_ATTEMPTS = int(os.getenv("MAX_ATTEMPTS", "4"))

# Optional filters when loading from CPCB stations table
STATE_FILTER = os.getenv("STATE_FILTER", "").strip()
CITY_FILTER = os.getenv("CITY_FILTER", "").strip()

# Locations input: JSON file, env JSON, and/or CPCB collector's stations table
LOCATIONS_FILE = os.getenv("LOCATIONS_FILE", "locations.json").strip()
LOCATIONS_ENV = os.getenv("LOCATIONS", "").strip()
STATIONS_SQLITE_PATH = os.getenv("STATIONS_SQLITE_PATH", "").strip()  # e.g. ../collector/aqi_history.db
STATIONS_DDB_TABLE = os.getenv("STATIONS_DDB_TABLE", "").strip()      # e.g. aqi_stations

# Storage: sqlite (default) or dynamodb
STORE = os.getenv("STORE", "sqlite").lower()
SQLITE_PATH = os.getenv("SQLITE_PATH", "meteo_history.db")
HOURLY_TABLE = os.getenv("METEO_HOURLY_TABLE", "meteo_hourly")
DAILY_TABLE = os.getenv("METEO_DAILY_TABLE", "meteo_daily")
LOCATIONS_TABLE = os.getenv("METEO_LOCATIONS_TABLE", "meteo_locations")
TTL_DAYS = int(os.getenv("TTL_DAYS", "30"))

# Open-Meteo Air Quality hourly variable -> our column name
# Deliberately excludes us_aqi / european_aqi (compute CPCB AQI from pm25/pm10 instead).
# Note: ammonia is only available on Open-Meteo's European domain (cams_europe), not globally.
AQ_VARS = {
    "pm2_5": "pm25",
    "pm10": "pm10",
    "nitrogen_dioxide": "no2",
    "sulphur_dioxide": "so2",
    "carbon_monoxide": "co",
    "ozone": "o3",
}
if os.getenv("INCLUDE_NH3", "").lower() in ("1", "true", "yes"):
    AQ_VARS["ammonia"] = "nh3"

# Open-Meteo Weather hourly variable -> our column name
WEATHER_VARS = {
    "temperature_2m": "temp_c",
    "relative_humidity_2m": "humidity_pct",
    "precipitation": "precip_mm",
    "precipitation_probability": "precip_prob",
    "wind_speed_10m": "wind_kmh",
    "wind_direction_10m": "wind_deg",
    "boundary_layer_height": "blh_m",
}

DAILY_VARS = ("sunrise", "sunset")
HOURLY_COLS = list(AQ_VARS.values()) + list(WEATHER_VARS.values())


# ---------------------------------------------------------------- helpers
def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")


def to_float(x, allow_negative=False):
    """None, '', NaN (and negative values unless allowed) become None."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    if v != v:  # NaN
        return None
    if not allow_negative and v < 0:
        return None
    return v


def parse_utc_iso(text):
    """Open-Meteo returns '2026-12-17T10:00' when timezone=GMT. Return aware UTC datetime."""
    raw = (text or "").strip()
    if not raw:
        return None
    for fmt in ("%Y-%m-%dT%H:%M", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(raw, fmt).replace(tzinfo=timezone.utc)
        except ValueError:
            continue
    return None


def _normalize_location(item):
    """Validate and normalize one location dict -> {location_id, name, city, state, lat, lon}."""
    lat = to_float(item.get("lat", item.get("latitude")), allow_negative=True)
    lon = to_float(item.get("lon", item.get("longitude")), allow_negative=True)
    if lat is None or lon is None:
        return None
    name = item.get("name") or item.get("station") or f"{lat:.4f},{lon:.4f}"
    city = item.get("city") or ""
    state = item.get("state") or ""
    lid = (
        item.get("location_id")
        or item.get("station_id")
        or item.get("id")
        or (f"{slug(city)}__{slug(name)}" if city else slug(name))
    )
    if not lid:
        lid = f"loc_{lat:.4f}_{lon:.4f}".replace(".", "_").replace("-", "m")
    return {
        "location_id": lid,
        "name": name,
        "city": city,
        "state": state,
        "lat": round(lat, 5),
        "lon": round(lon, 5),
    }


def _matches_filters(loc):
    if STATE_FILTER and (loc.get("state") or "").strip().lower() != STATE_FILTER.lower():
        return False
    if CITY_FILTER and (loc.get("city") or "").strip().lower() != CITY_FILTER.lower():
        return False
    return True


def _load_stations_from_sqlite(path):
    if not os.path.exists(path):
        log.warning("STATIONS_SQLITE_PATH %s does not exist; skipping", path)
        return []
    con = sqlite3.connect(path)
    try:
        con.row_factory = sqlite3.Row
        rows = con.execute("SELECT station_id, name, city, state, lat, lon FROM stations").fetchall()
        return [dict(r) for r in rows]
    finally:
        con.close()


def _load_stations_from_dynamodb(table_name):
    import boto3

    table = boto3.resource("dynamodb").Table(table_name)
    items = []
    resp = table.scan()
    items.extend(resp.get("Items", []))
    while "LastEvaluatedKey" in resp:
        resp = table.scan(ExclusiveStartKey=resp["LastEvaluatedKey"])
        items.extend(resp.get("Items", []))
    return items


def load_locations():
    """
    Load and deduplicate target locations from:
      1. LOCATIONS env var (JSON array or 'name@lat,lon;...')
      2. LOCATIONS_FILE (default locations.json, resolved relative to script if needed)
      3. STATIONS_SQLITE_PATH / STATIONS_DDB_TABLE (optional, to match CPCB stations)
    """
    raw_items = []

    if LOCATIONS_ENV:
        if LOCATIONS_ENV.startswith("["):
            raw_items.extend(json.loads(LOCATIONS_ENV))
        else:
            for part in LOCATIONS_ENV.split(";"):
                part = part.strip()
                if not part:
                    continue
                if "@" in part:
                    name, coords = part.split("@", 1)
                else:
                    name, coords = "", part
                lat_s, lon_s = coords.split(",", 1)
                raw_items.append({"name": name.strip() or None, "lat": lat_s.strip(), "lon": lon_s.strip()})

    if LOCATIONS_FILE:
        candidate = LOCATIONS_FILE
        if not os.path.exists(candidate):
            local_candidate = os.path.join(os.path.dirname(__file__), LOCATIONS_FILE)
            if os.path.exists(local_candidate):
                candidate = local_candidate
        if os.path.exists(candidate):
            with open(candidate, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    raw_items.extend(data)
                else:
                    raise ValueError(f"{candidate} must contain a JSON list of locations")

    if STATIONS_SQLITE_PATH:
        raw_items.extend(_load_stations_from_sqlite(STATIONS_SQLITE_PATH))

    if STATIONS_DDB_TABLE:
        raw_items.extend(_load_stations_from_dynamodb(STATIONS_DDB_TABLE))

    locations = {}
    for item in raw_items:
        loc = _normalize_location(item)
        if loc and _matches_filters(loc):
            locations.setdefault(loc["location_id"], loc)
    return list(locations.values())


# ---------------------------------------------------------------- fetching
def make_session():
    s = requests.Session()
    s.headers["User-Agent"] = "Mozilla/5.0 (compatible; CricketAQI-meteo-collector/1.0)"
    return s


def get_json(session, url, params):
    """One Open-Meteo API call with retries, 429 backoff, and clear error reporting."""
    last = ""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            resp = session.get(url, params=params, timeout=TIMEOUT)
            if resp.status_code == 400:
                raise ValueError(f"Open-Meteo rejected request (HTTP 400): {resp.text[:300]}")
            if resp.status_code == 429:
                wait = int(resp.headers.get("Retry-After", 10 * attempt))
                log.warning("Rate limited (429) on %s; sleeping %ds", url, wait)
                time.sleep(wait)
                continue
            resp.raise_for_status()
            return resp.json()
        except ValueError:
            raise
        except requests.RequestException as e:
            last = str(e)
            log.warning("%s attempt %d/%d failed: %s", url, attempt, MAX_ATTEMPTS, last[:160])
            if attempt < MAX_ATTEMPTS:
                time.sleep(3 * attempt)
    raise RuntimeError(f"Open-Meteo failed after {MAX_ATTEMPTS} attempts ({url}). Last error: {last[:200]}")


def _as_list(payload, expected_len):
    """Open-Meteo returns a dict for 1 coordinate and a list for 2+ coordinates."""
    if isinstance(payload, list):
        items = payload
    elif isinstance(payload, dict):
        items = [payload]
    else:
        raise ValueError(f"Unexpected Open-Meteo payload type: {type(payload).__name__}")
    if len(items) != expected_len:
        raise ValueError(f"Expected {expected_len} location results, got {len(items)}")
    return items


def fetch_batch(session, batch):
    """Fetch Air Quality and Weather forecasts for one batch of locations."""
    lats = ",".join(str(loc["lat"]) for loc in batch)
    lons = ",".join(str(loc["lon"]) for loc in batch)
    common = {
        "latitude": lats,
        "longitude": lons,
        "past_days": PAST_DAYS,
        "forecast_days": FORECAST_DAYS,
        "timezone": "GMT",
    }

    aq_payload = get_json(session, AQ_URL, {**common, "hourly": ",".join(AQ_VARS.keys())})
    wx_payload = get_json(
        session,
        WEATHER_URL,
        {**common, "hourly": ",".join(WEATHER_VARS.keys()), "daily": ",".join(DAILY_VARS)},
    )
    return _as_list(aq_payload, len(batch)), _as_list(wx_payload, len(batch))


def parse_batch(batch, aq_items, wx_items):
    """
    Merge Open-Meteo Air Quality and Weather payloads into:
      hourly: {(location_id, ts_utc): {pm25: .., temp_c: .., ...}}
      daily:  {(location_id, date_utc): {"sunrise_utc": .., "sunset_utc": ..}}
    Matches each response back to its location by index (Open-Meteo snaps lat/lon to its grid).
    """
    hourly, daily = {}, {}
    for loc, aq, wx in zip(batch, aq_items, wx_items):
        lid = loc["location_id"]

        aq_h = aq.get("hourly") or {}
        aq_times = aq_h.get("time") or []
        for idx, t_str in enumerate(aq_times):
            ts = parse_utc_iso(t_str)
            if ts is None:
                continue
            row = hourly.setdefault((lid, ts), {})
            for api_key, col in AQ_VARS.items():
                vals = aq_h.get(api_key)
                if vals and idx < len(vals):
                    val = to_float(vals[idx], allow_negative=False)
                    if val is not None:
                        row[col] = val

        wx_h = wx.get("hourly") or {}
        wx_times = wx_h.get("time") or []
        for idx, t_str in enumerate(wx_times):
            ts = parse_utc_iso(t_str)
            if ts is None:
                continue
            row = hourly.setdefault((lid, ts), {})
            for api_key, col in WEATHER_VARS.items():
                vals = wx_h.get(api_key)
                if vals and idx < len(vals):
                    val = to_float(vals[idx], allow_negative=(col == "temp_c"))
                    if val is not None:
                        row[col] = val

        wx_d = wx.get("daily") or {}
        d_dates = wx_d.get("time") or []
        sunrises = wx_d.get("sunrise") or []
        sunsets = wx_d.get("sunset") or []
        for idx, date_str in enumerate(d_dates):
            sr = parse_utc_iso(sunrises[idx]) if idx < len(sunrises) else None
            ss = parse_utc_iso(sunsets[idx]) if idx < len(sunsets) else None
            if sr or ss:
                daily[(lid, date_str)] = {
                    "sunrise_utc": sr.isoformat(timespec="seconds") if sr else None,
                    "sunset_utc": ss.isoformat(timespec="seconds") if ss else None,
                }
    return hourly, daily


def fetch_all(session, locations):
    """Fetch all locations in chunks, keeping partial results if a later batch fails."""
    all_hourly, all_daily = {}, {}
    total_batches = (len(locations) + BATCH_SIZE - 1) // BATCH_SIZE
    for i in range(0, len(locations), BATCH_SIZE):
        batch = locations[i : i + BATCH_SIZE]
        batch_num = i // BATCH_SIZE + 1
        try:
            aq_items, wx_items = fetch_batch(session, batch)
        except RuntimeError:
            if all_hourly:
                log.warning("Stopping early at batch %d/%d with %d hourly rows", batch_num, total_batches, len(all_hourly))
                break
            raise
        h, d = parse_batch(batch, aq_items, wx_items)
        all_hourly.update(h)
        all_daily.update(d)
        log.info("fetched batch %d / %d (%d locations -> %d hourly rows total)", batch_num, total_batches, len(batch), len(all_hourly))
        if batch_num < total_batches:
            time.sleep(0.5)
    return all_hourly, all_daily


# ---------------------------------------------------------------- storage
class SQLiteStore:
    """Local file database for Open-Meteo hourly air-quality + weather forecasts."""

    def __init__(self, path=SQLITE_PATH):
        self.db = sqlite3.connect(path)
        cols = ", ".join(f"{c} REAL" for c in HOURLY_COLS)
        self.db.executescript(
            f"""
            CREATE TABLE IF NOT EXISTS locations (
                location_id TEXT PRIMARY KEY,
                name TEXT, city TEXT, state TEXT, lat REAL, lon REAL
            );
            CREATE TABLE IF NOT EXISTS meteo_hourly (
                location_id TEXT NOT NULL,
                ts_utc TEXT NOT NULL,
                {cols},
                lead_hours REAL,
                fetched_at TEXT,
                PRIMARY KEY (location_id, ts_utc)
            );
            CREATE TABLE IF NOT EXISTS meteo_daily (
                location_id TEXT NOT NULL,
                date_utc TEXT NOT NULL,
                sunrise_utc TEXT,
                sunset_utc TEXT,
                fetched_at TEXT,
                PRIMARY KEY (location_id, date_utc)
            );
            """
        )

    def save(self, locations, hourly, daily, now_utc=None):
        now_utc = now_utc or datetime.now(timezone.utc)
        fetched_at = now_utc.isoformat(timespec="seconds")
        placeholders = ", ".join("?" * len(HOURLY_COLS))
        hourly_sql = (
            f"INSERT OR REPLACE INTO meteo_hourly "
            f"(location_id, ts_utc, {', '.join(HOURLY_COLS)}, lead_hours, fetched_at) "
            f"VALUES (?, ?, {placeholders}, ?, ?)"
        )
        daily_sql = (
            "INSERT OR REPLACE INTO meteo_daily (location_id, date_utc, sunrise_utc, sunset_utc, fetched_at) "
            "VALUES (?, ?, ?, ?, ?)"
        )
        with self.db:
            self.db.executemany(
                "INSERT OR REPLACE INTO locations VALUES (?, ?, ?, ?, ?, ?)",
                [(l["location_id"], l["name"], l["city"], l["state"], l["lat"], l["lon"]) for l in locations],
            )
            hourly_rows = [
                [
                    lid,
                    ts.isoformat(timespec="seconds"),
                    *[vals.get(c) for c in HOURLY_COLS],
                    round((ts - now_utc).total_seconds() / 3600.0, 2),
                    fetched_at,
                ]
                for (lid, ts), vals in hourly.items()
            ]
            self.db.executemany(hourly_sql, hourly_rows)
            daily_rows = [
                [lid, date_str, vals.get("sunrise_utc"), vals.get("sunset_utc"), fetched_at]
                for (lid, date_str), vals in daily.items()
            ]
            self.db.executemany(daily_sql, daily_rows)
        return len(hourly_rows), len(daily_rows)

    def close(self):
        self.db.close()


def _dec(v):
    return Decimal(str(round(v, 3)))  # DynamoDB does not accept Python floats


class DynamoStore:
    """DynamoDB: meteo_hourly (PK location_id, SK ts_iso, TTL 'ttl'), meteo_daily, meteo_locations."""

    def __init__(self):
        import boto3  # preinstalled on Lambda

        ddb = boto3.resource("dynamodb")
        self.hourly = ddb.Table(HOURLY_TABLE)
        self.daily = ddb.Table(DAILY_TABLE)
        self.locations = ddb.Table(LOCATIONS_TABLE)

    def save(self, locations, hourly, daily, now_utc=None):
        now_utc = now_utc or datetime.now(timezone.utc)
        fetched_at = now_utc.isoformat(timespec="seconds")
        ttl = int((now_utc + timedelta(days=TTL_DAYS)).timestamp())

        with self.locations.batch_writer() as bw:
            for loc in locations:
                bw.put_item(
                    Item={k: (_dec(v) if isinstance(v, float) else v) for k, v in loc.items() if v is not None}
                )

        with self.hourly.batch_writer() as bw:
            for (lid, ts), vals in hourly.items():
                lead = round((ts - now_utc).total_seconds() / 3600.0, 2)
                item = {
                    "location_id": lid,
                    "ts_iso": ts.isoformat(timespec="seconds"),
                    "lead_hours": _dec(lead),
                    "fetched_at": fetched_at,
                    "ttl": ttl,
                    **{k: _dec(v) for k, v in vals.items()},
                }
                bw.put_item(Item=item)

        with self.daily.batch_writer() as bw:
            for (lid, date_str), vals in daily.items():
                item = {
                    "location_id": lid,
                    "date_utc": date_str,
                    "fetched_at": fetched_at,
                    "ttl": ttl,
                    **{k: v for k, v in vals.items() if v is not None},
                }
                bw.put_item(Item=item)

        return len(hourly), len(daily)


# ---------------------------------------------------------------- entry points
def make_store():
    return DynamoStore() if STORE == "dynamodb" else SQLiteStore()


def run(store=None, locations=None):
    locations = locations if locations is not None else load_locations()
    if not locations:
        log.warning("No locations configured. Check LOCATIONS_FILE, LOCATIONS, or STATIONS_SQLITE_PATH.")
        return {"locations": 0, "hourly_rows": 0, "daily_rows": 0}

    store = store or make_store()
    hourly, daily = fetch_all(make_session(), locations)
    if not hourly:
        log.warning("Open-Meteo returned no hourly rows; nothing saved.")
        return {"locations": len(locations), "hourly_rows": 0, "daily_rows": 0}

    h_saved, d_saved = store.save(locations, hourly, daily)
    summary = {
        "locations": len(locations),
        "hourly_rows": h_saved,
        "daily_rows": d_saved,
    }
    log.info("done: %s", summary)
    return summary


def lambda_handler(event, context):  # AWS Lambda entry point
    return run()


if __name__ == "__main__":
    run()
