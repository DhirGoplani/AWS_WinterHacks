"""
Quick connection check:  python probe.py
Fetches 5 records, prints how long it took, any status/message fields from the
API, and the first two raw records, so you can confirm the real field names.
"""
import json
import time

import collector

t = time.time()
data = collector.get_page(
    collector.make_session(),
    {"api-key": collector.API_KEY, "format": "json", "limit": 5, "offset": 0},
)
print(f"OK in {time.time() - t:.1f}s | total={data.get('total')} count={data.get('count')}")
print("resource id in use:", collector.RESOURCE_ID)

# everything except the records themselves (status, message, field definitions...)
meta = {k: v for k, v in data.items() if k != "records"}
print("meta:", json.dumps(meta, indent=2)[:1500])

records = data.get("records", [])
if not records:
    print("\nNo records. Most likely a wrong OGD_RESOURCE_ID: copy it from the "
          "GET /resource/... line on the dataset's API tab.")
else:
    print(json.dumps(records[:2], indent=2))