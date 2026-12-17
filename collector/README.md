# AQI collector

Pulls the live CPCB feed from data.gov.in, keeps one row per station per update, and skips readings it has already stored.

## 1. Run it locally (5 minutes)

```bash
cd ingest
python -m venv venv
source venv/bin/activate            # Windows: venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env                # then put your OGD_API_KEY in .env
python collector.py                 # first run: lots of new rows
python collector.py                 # second run: new_rows should be ~0 (dedupe works)
python history.py                   # coverage per station
```

Expected log line: `done: {'records': 3500, 'stations': 480, 'readings_seen': 480, 'new_rows': 480}` (numbers vary).

If it fails:
- `403` or `401`: wrong or missing API key.
- Read timeouts: the API is often slow. Run `python probe.py` (fetches 5 records). If that works, the collector's small pages and retries should too; try `PAGE_SIZE=100` or `READ_TIMEOUT=180` in `.env`. If probe also times out, try again later or from another network.
- `total=0` or empty records: almost always a wrong `OGD_RESOURCE_ID` (the correct one for this dataset is `3b01bcb8-0b14-4abf-b6f2-c1bfd384ba69`) or a filter that matches nothing.
- `404` or empty records: open the dataset page on data.gov.in, check the API tab, and set `OGD_RESOURCE_ID`.
- Run once and print one record (`print(records[0])`) to confirm field names (`station`, `city`, `last_update`, `pollutant_id`, `avg_value`, `latitude`, `longitude`).

## 2. Schedule it

Duplicates are ignored, so polling every 30 minutes is harmless and catches late updates.

**Linux / WSL / macOS (cron)** — WSL only runs while it is open, so the laptop must stay on:
```cron
*/30 * * * * cd /home/you/ingest && ./venv/bin/python collector.py >> collector.log 2>&1
```

**Windows (Task Scheduler)** — set `SQLITE_PATH` to an absolute path in `.env`:
```bat
schtasks /create /tn "AQICollector" /sc minute /mo 30 /tr "cmd /c cd /d C:\path\to\ingest && venv\Scripts\python.exe collector.py >> collector.log 2>&1"
```

A laptop misses data whenever it sleeps. The AWS setup below is more reliable and fits the hackathon theme.

## 3. AWS: EventBridge + Lambda + DynamoDB

### Tables
```bash
aws dynamodb create-table --table-name aqi_readings \
  --attribute-definitions AttributeName=station_id,AttributeType=S AttributeName=ts_iso,AttributeType=S \
  --key-schema AttributeName=station_id,KeyType=HASH AttributeName=ts_iso,KeyType=RANGE \
  --billing-mode PAY_PER_REQUEST

aws dynamodb update-time-to-live --table-name aqi_readings \
  --time-to-live-specification Enabled=true,AttributeName=ttl

aws dynamodb create-table --table-name aqi_stations \
  --attribute-definitions AttributeName=station_id,AttributeType=S \
  --key-schema AttributeName=station_id,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST
```

### Package and deploy
`boto3` is already in the Lambda runtime; `requests` is not.
```bash
mkdir package
pip install requests -t package/
cp collector.py package/
cd package && zip -r ../collector.zip . && cd ..
```
In the Lambda console (or CLI):
- Runtime Python 3.12, handler `collector.lambda_handler`, upload `collector.zip`.
- Timeout 120 s, memory 256 MB.
- Environment variables: `STORE=dynamodb`, `OGD_API_KEY=...`, `READINGS_TABLE`, `STATIONS_TABLE`, optionally `STATE_FILTER`.
- Execution role: basic Lambda logging plus `dynamodb:PutItem` and `dynamodb:BatchWriteItem` on both tables.
- Trigger: EventBridge schedule `cron(5,35 * * * ? *)` (minutes 5 and 35 of every hour).

Test with the console's "Test" button, then check the `aqi_readings` table for items. For anything beyond a hackathon, move the API key into Secrets Manager or SSM Parameter Store.

## 4. Notes
- Data is stored as UTC; the feed's IST `last_update` is converted on the way in. Bucket by IST hour when building daily profiles.
- Values are the feed's raw hourly pollutant averages. Glitch filtering (e.g. PM2.5 stuck at 0 or above ~1000) belongs in the profile step, not here, so you never lose raw data.
- Stations come and go. `history.py` shows who actually has enough days of data.
- A local SQLite file is also a useful offline fallback to demo from if the live API is down.