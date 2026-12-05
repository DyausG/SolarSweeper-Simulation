<picture>
  <source media="(prefers-color-scheme: dark)" srcset="src/assets/mark-for-dark-bg.svg">
  <img src="src/assets/mark-for-light-bg.svg" alt="" width="48" height="45">
</picture>

# Solar Sweeper

Solar Sweeper is a solar monitoring and robot cleaning dashboard. It brings together measured solar production, weather observations, cleaning runs, device status, and alerts. React provides the dashboard, FastAPI and SQLite handle application data, and Mosquitto connects the backend to the C++ edge daemon.

## Run the demo

Install Git and Docker with Compose v2. From the Capstone folder, clone the edge daemon at the revision used by this project and start the services.

```bash
git clone git@github.com:rohanmalhotracodes/Solar-Sweeper-Edge-Daemon.git
git -C Solar-Sweeper-Edge-Daemon checkout dfe057c6a0bfb2bdfab7b12c6acec62eca76d223
docker compose up -d --build --wait
```

Open [localhost:8080](http://localhost:8080/) and select **Fill demo credentials**, or sign in with `admin@solarsweeper.com` and `admin123`.

| Page | What to try |
| --- | --- |
| Overview and Telemetry | Compare recorded and expected generation. Select a meter to see its last recorded hour. |
| Weather | View recorded ambient temperature, wind speed, and irradiance at the NIST arrays. |
| Cleaning Operations | Select **Start Cleaning**. Select **Pause Cleaning** to finish the current sector and hold the run. Select **Resume Cleaning** to continue at the next sector. |
| Emergency Stop and Alerts | Confirm an emergency stop on the demo rig, review its alert, and use **Reset Fault** to run the boot self-test. |
| Reports | Export meter totals as CSV, print the report, or select **Recent Robot Runs** for recent cleaning cycles. |

The demo uses the C++ state machine and MQTT client with mock vision and actuators. The Compose build applies [the mock vision patch](backend/edge-mock-vision.patch) and [the sector pause patch](backend/edge-pause.patch). The SQLite database, broker state, and edge cache persist in Docker volumes.

## Demo data

- **NIST Campus PV Arrays** supplies 127,262 one-minute measurements from the canopy, ground-mounted, and rooftop arrays from July 1 through July 30, 2016. Actual DC production is measured. Expected generation and power loss are model estimates. [NIST dataset](https://doi.org/10.18434/M3S67G)
- **University of Cyprus** supplies the cleaning comparison. The demo shows 201 matched daylight intervals for uncleaned, seasonally cleaned, and daily-cleaned panels. [Zenodo dataset](https://zenodo.org/records/22960421)

The four original downloads are in [`backend/data/sources/`](backend/data/sources). The app image uses the smaller prepared files in [`backend/datasets/`](backend/datasets). See the [data documentation](backend/datasets/README.md) for licenses, checksums, and preparation instructions.

## Develop and verify locally

Use Node 24 and Python 3.12. Start the broker and edge daemon in Docker and run FastAPI locally.

```bash
docker compose up -d --build mqtt edge
python3.12 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
npm ci
SOLAR_MQTT_CLIENT_ID=solar-dashboard-dev .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

In another terminal, run `npm run dev` and open the Vite URL. Vite proxies the API and WebSocket to FastAPI. To serve the compiled frontend through FastAPI, run `npm run build`.

```bash
.venv/bin/python -m backend.smoke
# For a local FastAPI instance, add --url http://127.0.0.1:8000.
docker compose logs -f app mqtt edge
```

The smoke test covers login, cleaning commands and robot state, emergency stop and reset, reports, alerts, and WebSocket updates on the mock rig. Run `docker compose down` to stop the services.

## Connect deployed equipment

Copy [the registry example](backend/registry.example.json) to `backend/registry.json`. Match the site and device IDs to the deployed equipment. Set each robot's `deviceId` to the daemon’s MQTT `client_id`, then set `mock.network_client` to `false` in the daemon config to use MQTT. Registry entries can override command suffixes with `commandTopics` and telemetry suffixes with `telemetryTopics`.

Sector pause and resume are available when the daemon advertises support in sector-stepped mode. Build the daemon with [the sector pause patch](backend/edge-pause.patch) and keep the `PAUSE` and `RESUME` routes when using a custom MQTT route list. Use the physical emergency stop for immediate intervention.

| Variable | Purpose |
| --- | --- |
| `SOLAR_MODE=live` | Use registered equipment and live readings |
| `SOLAR_ADMIN_EMAIL`, `SOLAR_ADMIN_PASSWORD` | Operator credentials. Live mode requires a password of at least 12 characters. |
| `SOLAR_ORIGIN` | Dashboard origin, such as `https://solar.example.com` |
| `SOLAR_REGISTRY`, `SOLAR_DB` | Optional registry and SQLite paths |
| `SOLAR_MQTT_HOST`, `SOLAR_MQTT_PORT` | Broker address |
| `SOLAR_MQTT_USER`, `SOLAR_MQTT_PASSWORD` | Broker credentials |
| `SOLAR_MQTT_TLS=1`, `SOLAR_MQTT_CA` | Broker TLS and optional CA file |
| `SOLAR_MQTT_CLIENT_ID` | Persistent subscriber ID. The default is `solar-dashboard`. |
| `SOLAR_WEATHER_API_KEY` | Optional WeatherAPI forecasts in live mode or a demo registry without an archive |
| `VITE_SITE_URL` | Public site URL at frontend build time for branded link previews |

Use an authenticated broker with ACLs and expose FastAPI over HTTPS with WebSocket forwarding for a live deployment. For live solar telemetry, register a meter that publishes JSON to `<topicPrefix>/telemetry/power` with MQTT QoS 1. Use UTC epoch milliseconds for the end of each nonoverlapping measurement interval.

```json
{
  "device_id": "meter-a",
  "message_id": "meter-a-1796373000000",
  "timestamp_ms": 1796373000000,
  "interval_seconds": 60,
  "powerKw": 410,
  "expectedPowerKw": 520,
  "voltage": 640,
  "current": 640.6,
  "panelTempC": 54,
  "ambientTempC": 36,
  "irradianceWm2": 875
}
```
