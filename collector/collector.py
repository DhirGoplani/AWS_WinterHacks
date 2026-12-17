"""
CPCB real-time AQI collector (data.gov.in OGD API).

Local (SQLite):     python collector.py
AWS (DynamoDB):     Lambda handler = collector.lambda_handler, with STORE=dynamodb

What it does on every run:
  1. Pulls the full live feed (paginated).
  2. Pivots "one row per pollutant" into "one row per station per update".
  3. Stores only readings it has not seen before (dedupe on station + last_update).

Raw pollutant values are stored, not AQI, so you can recompute AQI any time.
"""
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
log = logging.getLogger("collector")
logging.getLogger("urllib3").setLevel(logging.ERROR)

# ---------------------------------------------------------------- config
IST = timezone(timedelta(hours=5, minutes=30))  # India has no DST

API_KEY = os.getenv("OGD_API_KEY", "")
# Real-time AQI resource id. Confirm it on the dataset page's API tab if calls fail.
RESOURCE_ID = os.getenv("OGD_RESOURCE_ID", "3b01bcb8-0b14-4abf-b6f2-c1bfd384ba69")
BASE_URL = f"https://api.data.gov.in/resource/{RESOURCE_ID}"
STATE_FILTER = os.getenv("STATE_FILTER", "").strip()  # empty = all of India
CITY_FILTER = os.getenv("CITY_FILTER", "").strip()
PAGE_SIZE = int(os.getenv("PAGE_SIZE", "200"))  # smaller pages: the API is slow on big ones
TIMEOUT = (10, int(os.getenv("READ_TIMEOUT", "120")))  # (connect, read) seconds
MAX_ATTEMPTS = int(os.getenv("MAX_ATTEMPTS", "4"))

STORE = os.getenv("STORE", "sqlite").lower()  # "sqlite" or "dynamodb"
SQLITE_PATH = os.getenv("SQLITE_PATH", "aqi_history.db")
READINGS_TABLE = os.getenv("READINGS_TABLE", "aqi_readings")
STATIONS_TABLE = os.getenv("STATIONS_TABLE", "aqi_stations")
TTL_DAYS = int(os.getenv("TTL_DAYS", "60"))

# feed pollutant_id -> our column name
POLLUTANTS = {
    "PM2.5": "pm25",
    "PM10": "pm10",
    "NO2": "no2",
    "NH3": "nh3",
    "SO2": "so2",
    "CO": "co",
    "OZONE": "o3",
}
COLS = list(POLLUTANTS.values())


# ---------------------------------------------------------------- fetching
class ApiKeyError(Exception):
    pass


def make_session():
    s = requests.Session()
    s.headers["User-Agent"] = "Mozilla/5.0 (compatible; CricketAQI-collector/1.0)"
    return s


def _safe(exc):
    """Error text with the API key removed, so the key never lands in logs."""
    text = str(exc)
    return text.replace(API_KEY, "***") if API_KEY else text


def get_page(session, params):
    """One API call with its own retries and backoff. Never prints the API key."""
    last = ""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        try:
            resp = session.get(BASE_URL, params=params, timeout=TIMEOUT)
            if resp.status_code in (401, 403):
                raise ApiKeyError(f"API key rejected (HTTP {resp.status_code}). Check OGD_API_KEY in .env")
            resp.raise_for_status()
            return resp.json()
        except ApiKeyError:
            raise
        except (requests.RequestException, ValueError) as e:
            last = _safe(e)
            log.warning("offset=%s attempt %d/%d failed: %s", params.get("offset"), attempt, MAX_ATTEMPTS, last[:160])
            if attempt < MAX_ATTEMPTS:
                time.sleep(5 * attempt)
    raise RuntimeError(f"data.gov.in did not answer after {MAX_ATTEMPTS} attempts. Last error: {last[:200]}")


def fetch_records(session):
    """Download the live feed page by page. Keeps partial results if a later page fails."""
    if not API_KEY:
        raise RuntimeError("OGD_API_KEY is not set (get a free key from data.gov.in)")

    records, offset = [], 0
    while True:
        params = {"api-key": API_KEY, "format": "json", "limit": PAGE_SIZE, "offset": offset}
        if STATE_FILTER:
            params["filters[state]"] = STATE_FILTER
        if CITY_FILTER:
            params["filters[city]"] = CITY_FILTER

        try:
            data = get_page(session, params)
        except RuntimeError:
            if records:  # duplicates are ignored on save, so a partial run is harmless
                log.warning("Stopping early with %d records (page at offset %d failed)", len(records), offset)
                break
            raise

        batch = data.get("records", [])
        records.extend(batch)
        offset += len(batch)
        total = int(data.get("total", offset))
        log.info("fetched %d / %d records", offset, total)
        if not batch or offset >= total:
            break
        time.sleep(0.5)  # be polite to the API
    return records


# ---------------------------------------------------------------- parsing
def slug(text):
    return re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")


def to_float(x):
    """'NA', '', None, NaN and negative sentinels become None."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if v == v and v >= 0 else None


def parse_last_update(text):
    """Feed gives IST like '15-12-2026 10:00:00'. Return an aware UTC datetime."""
    for fmt in ("%d-%m-%Y %H:%M:%S", "%d-%m-%Y %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime((text or "").strip(), fmt).replace(tzinfo=IST).astimezone(timezone.utc)
        except ValueError:
            continue
    return None


def group_readings(records):
    """
    Returns:
      stations: {station_id: {station_id, name, city, state, lat, lon}}
      readings: {(station_id, ts_utc): {"pm25": .., "pm10": .., ...}}
    """
    stations, readings = {}, {}
    for r in records:
        ts = parse_last_update(r.get("last_update"))
        col = POLLUTANTS.get((r.get("pollutant_id") or "").strip().upper())
        value = to_float(r.get("avg_value", r.get("pollutant_avg")))  # feed uses avg_value; old name as fallback
        if ts is None or col is None or value is None:
            continue

        sid = f"{slug(r.get('city'))}__{slug(r.get('station'))}"
        if sid not in stations:
            stations[sid] = {
                "station_id": sid,
                "name": r.get("station"),
                "city": r.get("city"),
                "state": r.get("state"),
                "lat": to_float(r.get("latitude")),
                "lon": to_float(r.get("longitude")),
            }
        readings.setdefault((sid, ts), {})[col] = value
    return stations, readings


# ---------------------------------------------------------------- storage
class SQLiteStore:
    """Local file database. Perfect for development and a laptop cron job."""

    def __init__(self, path=SQLITE_PATH):
        self.db = sqlite3.connect(path)
        cols = ", ".join(f"{c} REAL" for c in COLS)
        self.db.executescript(
            f"""
            CREATE TABLE IF NOT EXISTS stations (
                station_id TEXT PRIMARY KEY,
                name TEXT, city TEXT, state TEXT, lat REAL, lon REAL
            );
            CREATE TABLE IF NOT EXISTS readings (
                station_id TEXT NOT NULL,
                ts_utc TEXT NOT NULL,
                {cols},
                fetched_at TEXT,
                PRIMARY KEY (station_id, ts_utc)
            );
            """
        )

    def save(self, stations, readings):
        fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        placeholders = ", ".join("?" * len(COLS))
        sql = (
            f"INSERT OR IGNORE INTO readings (station_id, ts_utc, {', '.join(COLS)}, fetched_at) "
            f"VALUES (?, ?, {placeholders}, ?)"
        )
        new = 0
        with self.db:
            self.db.executemany(
                "INSERT OR REPLACE INTO stations VALUES (?, ?, ?, ?, ?, ?)",
                [(s["station_id"], s["name"], s["city"], s["state"], s["lat"], s["lon"]) for s in stations.values()],
            )
            for (sid, ts), vals in readings.items():
                cur = self.db.execute(
                    sql, [sid, ts.isoformat(timespec="seconds"), *[vals.get(c) for c in COLS], fetched_at]
                )
                new += cur.rowcount  # 0 when the (station, last_update) already exists
        return new


def _dec(v):
    return Decimal(str(round(v, 3)))  # DynamoDB does not accept Python floats


class DynamoStore:
    """DynamoDB: readings (PK station_id, SK ts_iso, TTL attr 'ttl') + stations (PK station_id)."""

    def __init__(self):
        import boto3  # preinstalled on Lambda

        ddb = boto3.resource("dynamodb")
        self.readings = ddb.Table(READINGS_TABLE)
        self.stations = ddb.Table(STATIONS_TABLE)

    def save(self, stations, readings):
        from botocore.exceptions import ClientError

        with self.stations.batch_writer() as bw:
            for s in stations.values():
                bw.put_item(
                    Item={k: (_dec(v) if isinstance(v, float) else v) for k, v in s.items() if v is not None}
                )

        ttl = int((datetime.now(timezone.utc) + timedelta(days=TTL_DAYS)).timestamp())
        new = 0
        for (sid, ts), vals in readings.items():
            item = {
                "station_id": sid,
                "ts_iso": ts.isoformat(timespec="seconds"),
                "ttl": ttl,
                **{k: _dec(v) for k, v in vals.items()},
            }
            try:
                # only write if this (station, last_update) is new
                self.readings.put_item(Item=item, ConditionExpression="attribute_not_exists(station_id)")
                new += 1
            except ClientError as e:
                if e.response["Error"]["Code"] != "ConditionalCheckFailedException":
                    raise
        return new


# ---------------------------------------------------------------- entry points
def make_store():
    return DynamoStore() if STORE == "dynamodb" else SQLiteStore()


def run(store=None):
    store = store or make_store()
    records = fetch_records(make_session())
    if not records:
        log.warning("Feed returned no records; nothing saved. Check OGD_RESOURCE_ID (copy it from the GET /resource/... line on the dataset's API tab) and STATE_FILTER / CITY_FILTER.")
        return {"records": 0, "stations": 0, "readings_seen": 0, "new_rows": 0}

    stations, readings = group_readings(records)
    if not readings:
        fields = sorted(records[0].keys())
        log.error(
            "Got %d records but could not parse any. Fields in the feed: %s. "
            "Expected station, city, last_update, pollutant_id, avg_value.",
            len(records), fields,
        )
        return {"records": len(records), "stations": 0, "readings_seen": 0, "new_rows": 0}
    new = store.save(stations, readings)
    summary = {
        "records": len(records),
        "stations": len(stations),
        "readings_seen": len(readings),
        "new_rows": new,
    }
    log.info("done: %s", summary)
    return summary


def lambda_handler(event, context):  # AWS Lambda entry point
    return run()


if __name__ == "__main__":
    run()