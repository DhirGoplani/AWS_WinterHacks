# ClearPlay — Clear Air Window (`AWS_WinterHacks`)

ClearPlay discovers cricket grounds across India and ranks practical practice options using current CPCB air-quality station evidence, reading freshness, multi-station agreement, ground access verification, and current weather context.

## Repository Structure

* [`collector/`](./collector) — Scheduled CPCB real-time AQI collector (`data.gov.in` OGD feed → DynamoDB `aqi_stations`, `aqi_readings`).
* [`meteo_collector/`](./meteo_collector) — Scheduled Open-Meteo hourly air-quality & weather collector (`meteo_locations`, `meteo_hourly`, `meteo_daily`).
* [`backend/`](./backend) — FastAPI REST API, spatial lookup, CPCB AQI & recommendation engine, DynamoDB repositories, and automated test suite.
  * See **[`backend/README.md`](./backend/README.md)** for the detailed backend folder structure, architecture diagrams, workflow, API endpoints, and setup instructions.

## Quick Start (Backend)

```bash
cd backend
.venv\Scripts\activate          # Windows (or create venv with: python -m venv .venv)
uvicorn app.main:app --reload --port 8000
```

Open **`http://localhost:8000/docs`** for interactive Swagger API testing.
