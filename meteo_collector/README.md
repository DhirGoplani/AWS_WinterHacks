# Open-Meteo collector

Pulls modelled hourly air-quality concentrations (`pm2_5`, `pm10`, `no2`, `so2`, `co`, `o3`) and weather forecasts (`temperature_2m`, `relative_humidity_2m`, `precipitation`, `precipitation_probability`, `wind_speed_10m`, `wind_direction_10m`, `boundary_layer_height`, plus daily `sunrise`/`sunset`) from Open-Meteo (free, no API key required).

Per the project plan, `us_aqi` and `european_aqi` are **deliberately not fetched** — raw concentrations are stored so your AQI engine can apply the exact same CPCB sub-index function and station bias correction everywhere.

## 1. Run it locally

```bash
cd meteo_collector
python -m venv venv
source venv/bin/activate            # Windows: venv\Scripts\activate
pip install -r requirements.txt

python probe.py                     # quick check on 1 location (no key needed)
python collector.py                 # fetch all locations into meteo_history.db
python history.py                   # coverage per location
```

## 2. Choosing locations

`collector.py` merges and deduplicates locations from any combination of:
1. `LOCATIONS_FILE` (defaults to `locations.json`).
2. `LOCATIONS` env var (JSON list or `Name@lat,lon;...`).
3. `STATIONS_SQLITE_PATH` or `STATIONS_DDB_TABLE` (to pull Open-Meteo forecasts at every CPCB station coordinate for station bias correction).

Filter any of those with `STATE_FILTER` / `CITY_FILTER`.

## 3. Schedule it

Open-Meteo updates hourly, and rows in `meteo_hourly` are keyed by `(location_id, ts_utc)` (`INSERT OR REPLACE`), so polling every hour refreshes the forecast and recent past hours cleanly.

**Windows (Task Scheduler)** — set `SQLITE_PATH` to an absolute path in `.env`:
```bat
schtasks /create /tn "MeteoCollector" /sc minute /mo 60 /tr "cmd /c cd /d C:\path\to\meteo_collector && venv\Scripts\python.exe collector.py >> collector.log 2>&1"
```

## 4. AWS: EventBridge + Lambda + DynamoDB

### Tables
```bash
aws dynamodb create-table --table-name meteo_hourly \
  --attribute-definitions AttributeName=location_id,AttributeType=S AttributeName=ts_iso,AttributeType=S \
  --key-schema AttributeName=location_id,KeyType=HASH AttributeName=ts_iso,KeyType=RANGE \
  --billing-mode PAY_PER_REQUEST

aws dynamodb update-time-to-live --table-name meteo_hourly \
  --time-to-live-specification Enabled=true,AttributeName=ttl

aws dynamodb create-table --table-name meteo_daily \
  --attribute-definitions AttributeName=location_id,AttributeType=S AttributeName=date_utc,AttributeType=S \
  --key-schema AttributeName=location_id,KeyType=HASH AttributeName=date_utc,KeyType=RANGE \
  --billing-mode PAY_PER_REQUEST

aws dynamodb create-table --table-name meteo_locations \
  --attribute-definitions AttributeName=location_id,AttributeType=S \
  --key-schema AttributeName=location_id,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST
```

### Package and deploy
`boto3` is already in the Lambda runtime; `requests` is not.
```bash
mkdir package
pip install requests -t package/
cp collector.py locations.json package/
cd package && zip -r ../meteo_collector.zip . && cd ..
```
In the Lambda console (or CLI):
- Runtime Python 3.12, handler `collector.lambda_handler`, upload `meteo_collector.zip`.
- Timeout 120 s, memory 256 MB.
- Environment variables: `STORE=dynamodb`, `METEO_HOURLY_TABLE`, `METEO_DAILY_TABLE`, `METEO_LOCATIONS_TABLE`, and optionally `STATIONS_DDB_TABLE=aqi_stations` or `LOCATIONS`.
- Execution role: basic Lambda logging plus `dynamodb:PutItem` and `dynamodb:BatchWriteItem` on the `meteo_*` tables (and `dynamodb:Scan` on `aqi_stations` if `STATIONS_DDB_TABLE` is set).
- Trigger: EventBridge schedule `cron(10 * * * ? *)`.
