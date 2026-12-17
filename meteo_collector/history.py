"""
Read the collected Open-Meteo SQLite history/forecasts into pandas.

    python history.py                 # coverage table per location
    python history.py ahmedabad       # same, for one city
"""
import os
import sqlite3
import sys

import pandas as pd

DB = os.getenv("SQLITE_PATH", "meteo_history.db")


def _query(sql, params=(), path=DB):
    con = sqlite3.connect(path)
    try:
        return pd.read_sql_query(sql, con, params=params)
    finally:
        con.close()


def coverage(city=None, path=DB):
    """How many past + forecast hours does each location have?"""
    where, params = ("WHERE LOWER(l.city) = ?", [city.lower()]) if city else ("", [])
    df = _query(
        f"""
        SELECT l.city, l.name, h.location_id,
               COUNT(*) AS n_hours,
               COUNT(h.pm25) AS n_pm25,
               COUNT(h.temp_c) AS n_weather,
               MIN(h.ts_utc) AS first_ts,
               MAX(h.ts_utc) AS last_ts
        FROM meteo_hourly h JOIN locations l USING (location_id)
        {where}
        GROUP BY h.location_id
        ORDER BY n_hours DESC
        """,
        params,
        path,
    )
    if not df.empty:
        df["first_ts"] = pd.to_datetime(df["first_ts"], utc=True)
        df["last_ts"] = pd.to_datetime(df["last_ts"], utc=True)
        df["span_hours"] = ((df["last_ts"] - df["first_ts"]).dt.total_seconds() / 3600).round(1)
    return df


def load_location(location_id, path=DB):
    """Hourly series for one location: columns ts (UTC, tz-aware), pm25, pm10, ..., temp_c, wind_kmh, ..."""
    df = _query(
        "SELECT * FROM meteo_hourly WHERE location_id = ? ORDER BY ts_utc",
        [location_id],
        path,
    )
    df["ts"] = pd.to_datetime(df.pop("ts_utc"), utc=True)
    return df.drop(columns=["fetched_at"])


def load_daily(location_id, path=DB):
    """Daily sunrise/sunset (UTC) for one location."""
    return _query(
        "SELECT date_utc, sunrise_utc, sunset_utc FROM meteo_daily WHERE location_id = ? ORDER BY date_utc",
        [location_id],
        path,
    )


if __name__ == "__main__":
    pd.set_option("display.width", 180)
    print(coverage(sys.argv[1] if len(sys.argv) > 1 else None))
