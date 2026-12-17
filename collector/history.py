"""
Read the collected SQLite history into pandas.

    python history.py                 # coverage table: which stations have enough days?
    python history.py ahmedabad       # same, for one city
"""
import os
import sqlite3
import sys

import pandas as pd

DB = os.getenv("SQLITE_PATH", "aqi_history.db")


def _query(sql, params=(), path=DB):
    con = sqlite3.connect(path)
    try:
        return pd.read_sql_query(sql, con, params=params)
    finally:
        con.close()


def coverage(city=None, path=DB):
    """How much history does each station have? Use this to decide who gets a profile."""
    where, params = ("WHERE LOWER(s.city) = ?", [city.lower()]) if city else ("", [])
    df = _query(
        f"""
        SELECT s.city, s.name, r.station_id,
               COUNT(*) AS n_readings,
               COUNT(r.pm25) AS n_pm25,
               MIN(r.ts_utc) AS first_ts,
               MAX(r.ts_utc) AS last_ts
        FROM readings r JOIN stations s USING (station_id)
        {where}
        GROUP BY r.station_id
        ORDER BY n_readings DESC
        """,
        params,
        path,
    )
    df["first_ts"] = pd.to_datetime(df["first_ts"], utc=True)
    df["last_ts"] = pd.to_datetime(df["last_ts"], utc=True)
    df["days"] = ((df["last_ts"] - df["first_ts"]).dt.total_seconds() / 86400).round(1)
    return df


def load_station(station_id, path=DB):
    """Time series for one station: columns ts (UTC, tz-aware), pm25, pm10, ..."""
    df = _query(
        "SELECT * FROM readings WHERE station_id = ? ORDER BY ts_utc",
        [station_id],
        path,
    )
    df["ts"] = pd.to_datetime(df.pop("ts_utc"), utc=True)
    return df.drop(columns=["fetched_at"])


if __name__ == "__main__":
    pd.set_option("display.width", 160)
    print(coverage(sys.argv[1] if len(sys.argv) > 1 else None))