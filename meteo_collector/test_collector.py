"""Unit tests for the Open-Meteo collector (offline, mocked HTTP + temp SQLite)."""
import sqlite3
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

import collector


def _aq_payload(lat, lon, times, pm25, pm10):
    return {
        "latitude": lat,
        "longitude": lon,
        "hourly": {
            "time": times,
            "pm2_5": pm25,
            "pm10": pm10,
            "nitrogen_dioxide": [20.0] * len(times),
            "sulphur_dioxide": [5.0] * len(times),
            "carbon_monoxide": [300.0] * len(times),
            "ozone": [40.0] * len(times),
        },
    }


def _wx_payload(lat, lon, times, temps, dates, sunrises, sunsets):
    return {
        "latitude": lat,
        "longitude": lon,
        "hourly": {
            "time": times,
            "temperature_2m": temps,
            "relative_humidity_2m": [55.0] * len(times),
            "precipitation": [0.0] * len(times),
            "precipitation_probability": [10.0] * len(times),
            "wind_speed_10m": [8.5] * len(times),
            "wind_direction_10m": [270.0] * len(times),
            "boundary_layer_height": [450.0] * len(times),
        },
        "daily": {
            "time": dates,
            "sunrise": sunrises,
            "sunset": sunsets,
        },
    }


class TestMeteoCollector(unittest.TestCase):
    def test_parse_single_and_multi_location_preserves_index_and_negative_temp(self):
        locs = [
            {"location_id": "loc_a", "name": "A", "city": "Shimla", "state": "HP", "lat": 31.1, "lon": 77.17},
            {"location_id": "loc_b", "name": "B", "city": "Delhi", "state": "DL", "lat": 28.61, "lon": 77.21},
        ]
        times = ["2026-12-17T00:00", "2026-12-17T01:00"]
        aq_items = collector._as_list(
            [
                _aq_payload(31.2, 77.2, times, [15.0, None], [30.0, -5.0]),
                _aq_payload(28.6, 77.2, times, [180.0, 190.0], [260.0, 270.0]),
            ],
            2,
        )
        wx_items = collector._as_list(
            [
                _wx_payload(31.2, 77.2, times, [-2.5, 0.0], ["2026-12-17"], ["2026-12-17T01:45"], ["2026-12-17T11:55"]),
                _wx_payload(28.6, 77.2, times, [12.0, 14.0], ["2026-12-17"], ["2026-12-17T01:38"], ["2026-12-17T11:58"]),
            ],
            2,
        )

        hourly, daily = collector.parse_batch(locs, aq_items, wx_items)
        t0 = datetime(2026, 12, 17, 0, 0, tzinfo=timezone.utc)
        t1 = datetime(2026, 12, 17, 1, 0, tzinfo=timezone.utc)

        self.assertEqual(hourly[("loc_a", t0)]["temp_c"], -2.5)
        self.assertNotIn("pm25", hourly[("loc_a", t1)])  # None ignored
        self.assertNotIn("pm10", hourly[("loc_a", t1)])  # negative pollutant ignored
        self.assertEqual(hourly[("loc_b", t1)]["pm25"], 190.0)
        self.assertEqual(daily[("loc_b", "2026-12-17")]["sunrise_utc"], "2026-12-17T01:38:00+00:00")

        # Single dict payload also normalizes to a 1-item list
        single = collector._as_list(_aq_payload(23.0, 72.5, times, [50.0, 60.0], [80.0, 90.0]), 1)
        self.assertEqual(len(single), 1)

    def test_sqlite_upsert_and_run_with_mocked_http(self):
        with tempfile.TemporaryDirectory() as tmp:
            db_path = str(Path(tmp) / "meteo.db")
            locs = [
                {"location_id": "ahmedabad__campus", "name": "Campus", "city": "Ahmedabad", "state": "Gujarat", "lat": 23.0225, "lon": 72.5714}
            ]
            times = ["2026-12-17T06:00", "2026-12-17T07:00"]
            aq_single = _aq_payload(23.0, 72.6, times, [95.0, 110.0], [160.0, 175.0])
            wx_single = _wx_payload(23.0, 72.6, times, [22.0, 24.5], ["2026-12-17"], ["2026-12-17T01:40"], ["2026-12-17T12:25"])

            def fake_get_json(_session, url, _params):
                return aq_single if "air-quality" in url else wx_single

            store = collector.SQLiteStore(db_path)
            try:
                with patch.object(collector, "get_json", side_effect=fake_get_json):
                    summary1 = collector.run(store=store, locations=locs)
                    # Second run updates in place without duplicating PKs
                    summary2 = collector.run(store=store, locations=locs)
            finally:
                store.close()

            self.assertEqual(summary1, {"locations": 1, "hourly_rows": 2, "daily_rows": 1})
            self.assertEqual(summary2, {"locations": 1, "hourly_rows": 2, "daily_rows": 1})

            con = sqlite3.connect(db_path)
            try:
                count_h = con.execute("SELECT COUNT(*) FROM meteo_hourly").fetchone()[0]
                count_d = con.execute("SELECT COUNT(*) FROM meteo_daily").fetchone()[0]
                row = con.execute("SELECT pm25, temp_c, blh_m FROM meteo_hourly ORDER BY ts_utc LIMIT 1").fetchone()
            finally:
                con.close()

            self.assertEqual(count_h, 2)
            self.assertEqual(count_d, 1)
            self.assertEqual(row, (95.0, 22.0, 450.0))

    def test_load_locations_from_stations_sqlite_and_env(self):
        with tempfile.TemporaryDirectory() as tmp:
            stations_db = str(Path(tmp) / "aqi.db")
            con = sqlite3.connect(stations_db)
            con.execute("CREATE TABLE stations (station_id TEXT PRIMARY KEY, name TEXT, city TEXT, state TEXT, lat REAL, lon REAL)")
            con.execute("INSERT INTO stations VALUES ('ahmedabad__maninagar', 'Maninagar', 'Ahmedabad', 'Gujarat', 23.0, 72.6)")
            con.execute("INSERT INTO stations VALUES ('delhi__ito', 'ITO', 'Delhi', 'Delhi', 28.62, 77.24)")
            con.commit()
            con.close()

            with (
                patch.object(collector, "LOCATIONS_FILE", ""),
                patch.object(collector, "LOCATIONS_ENV", "Campus@23.03,72.55"),
                patch.object(collector, "STATIONS_SQLITE_PATH", stations_db),
                patch.object(collector, "STATIONS_DDB_TABLE", ""),
                patch.object(collector, "STATE_FILTER", ""),
                patch.object(collector, "CITY_FILTER", ""),
            ):
                loaded = collector.load_locations()

            ids = {l["location_id"] for l in loaded}
            self.assertEqual(ids, {"campus", "ahmedabad__maninagar", "delhi__ito"})

            with (
                patch.object(collector, "LOCATIONS_FILE", ""),
                patch.object(collector, "LOCATIONS_ENV", ""),
                patch.object(collector, "STATIONS_SQLITE_PATH", stations_db),
                patch.object(collector, "STATIONS_DDB_TABLE", ""),
                patch.object(collector, "STATE_FILTER", "Gujarat"),
                patch.object(collector, "CITY_FILTER", ""),
            ):
                filtered = collector.load_locations()

            self.assertEqual([l["location_id"] for l in filtered], ["ahmedabad__maninagar"])


if __name__ == "__main__":
    unittest.main()
