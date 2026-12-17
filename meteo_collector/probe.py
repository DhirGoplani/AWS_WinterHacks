"""
Quick connection check:  python probe.py
Fetches 1 location from both Open-Meteo Air Quality and Weather APIs, prints
timing, grid coordinates, units, and the first two hourly timestamps.
"""
import json
import time

import collector

locs = collector.load_locations()
target = locs[0] if locs else {"location_id": "sample_ahmedabad", "name": "Ahmedabad", "lat": 23.0225, "lon": 72.5714}

session = collector.make_session()
t = time.time()
aq_items, wx_items = collector.fetch_batch(session, [target])
elapsed = time.time() - t

aq, wx = aq_items[0], wx_items[0]
print(f"OK in {elapsed:.1f}s | target={target['name']} ({target['lat']}, {target['lon']})")
print(f"AQ grid=({aq.get('latitude')}, {aq.get('longitude')}) | WX grid=({wx.get('latitude')}, {wx.get('longitude')})")
print("AQ units:", json.dumps(aq.get("hourly_units", {})))
print("WX units:", json.dumps(wx.get("hourly_units", {})))

hourly, daily = collector.parse_batch([target], aq_items, wx_items)
sample_hours = [
    {"ts_utc": ts.isoformat(timespec="seconds"), **vals}
    for (_, ts), vals in sorted(hourly.items())[:2]
]
print("\nSample hourly rows (first 2):")
print(json.dumps(sample_hours, indent=2))

if daily:
    print("\nSample daily rows:")
    print(json.dumps({k[1]: v for k, v in sorted(daily.items())[:2]}, indent=2))
