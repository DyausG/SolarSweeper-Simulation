<picture>
  <source media="(prefers-color-scheme: dark)" srcset="src/assets/mark-for-dark-bg.svg">
  <img src="src/assets/mark-for-light-bg.svg" alt="" width="48" height="45">
</picture>

# Solar Sweeper

Solar Sweeper monitors solar sites and operates cleaning robots from the Capstone dashboard. React connects to a FastAPI backend over REST and WebSocket. The backend stores telemetry, alerts, operator commands, reports, and settings in SQLite. Mosquitto links the backend to the C++ Solar Sweeper Edge Daemon.

## Run the working demo

From the Capstone directory, use Docker Desktop or Docker Engine with Compose v2 and Git.

```bash
git clone git@github.com:rohanmalhotracodes/Solar-Sweeper-Edge-Daemon.git
git -C Solar-Sweeper-Edge-Daemon checkout dfe057c6a0bfb2bdfab7b12c6acec62eca76d223
docker compose up -d --build --wait
```

Open [Solar Sweeper](http://localhost:8080/) and use **Fill demo credentials** or sign in with `admin@solarsweeper.com` and `admin123`. The demo runs the C++ daemon’s actual state machine and MQTT client with mock actuators and vision. The solar and weather pages use recorded NIST measurements. Cleaning Operations also shows a University of Cyprus field study. [Demo data sources and preparation](backend/datasets/README.md)

1. Open **Cleaning Operations** and start a cycle when Sweeper-01 is idle. Watch its sector and check the completed run in Cleaning History.
2. Open **Emergency Stop**, select Sweeper-01, and confirm a stop. The dashboard waits for the edge to report the latched stop. Select **Reset Fault** after the stop to rerun the daemon’s boot self-test.
3. Review and resolve the event in **Alerts**. Use **Reports** for meter-derived totals, date-range filtering, CSV download, and the browser’s print or Save as PDF dialog.

```bash
docker compose ps
docker compose logs -f app mqtt edge
docker compose down
```

Compose keeps the database, broker state and daemon cache in named volumes. The Docker build applies [the mock vision patch](backend/edge-mock-vision.patch) to the pinned daemon checkout. The daemon’s original ONNX archive URL returned 404 during setup, so the demo builds without ONNX and runs the remaining C++ tests. The standalone daemon checkout can still use its original build for hardware and ONNX when the required runtime and model files are available.

## Local development

Run the broker and daemon in Docker and the app locally. Use Node 24 and Python 3.12.

```bash
docker compose up -d --build mqtt edge
python3.12 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
npm ci
SOLAR_MQTT_CLIENT_ID=solar-dashboard-dev .venv/bin/python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --reload
```

In a second terminal, run `npm run dev` and open the Vite URL. Vite proxies the API and WebSocket to FastAPI. To serve a production build directly through FastAPI, run `npm run build` before starting Uvicorn.

```bash
.venv/bin/python -m backend.smoke
# Use --url http://localhost:8000 if testing the locally served build.
```

The smoke test uses the demo rig to verify login, MQTT command confirmation, a completed cleaning cycle, emergency stop and reset, persistent alerts, WebSocket updates, settings, reporting, and logout.

## Connect deployed equipment

Set `VITE_SITE_URL` to the public dashboard URL when building for deployment so link previews can use the branded share image.

Copy [the registry example](backend/registry.example.json) to `backend/registry.json`. Set site and device IDs, site location, and each MQTT topic prefix to match the deployed equipment. The robot’s `deviceId` must match the daemon’s MQTT `client_id`. Set `mock.network_client` to `false` in the daemon configuration for MQTT. The dashboard uses the command and telemetry suffixes from the daemon’s current implementation. Set per-robot `commandTopics` or `telemetryTopics` overrides in the registry if the daemon uses custom suffixes.

Set these values on the FastAPI host. For a deployment, use an authenticated broker with ACLs and expose FastAPI through HTTPS with WebSocket forwarding. The bundled broker and demo credentials are for the loopback demo.

| Variable | Purpose |
| --- | --- |
| `SOLAR_MODE=live` | Use registered equipment and suppress demonstration readings and forecasts |
| `SOLAR_ADMIN_EMAIL`, `SOLAR_ADMIN_PASSWORD` | Operator credentials. Live mode requires a password of at least 12 characters |
| `SOLAR_ORIGIN` | Public dashboard origin, for example `https://solar.example.com` |
| `SOLAR_REGISTRY`, `SOLAR_DB` | Optional registry and SQLite file paths |
| `SOLAR_MQTT_HOST`, `SOLAR_MQTT_PORT` | Broker address |
| `SOLAR_MQTT_USER`, `SOLAR_MQTT_PASSWORD` | Optional broker credentials |
| `SOLAR_MQTT_TLS=1`, `SOLAR_MQTT_CA` | Broker TLS and optional CA file |
| `SOLAR_MQTT_CLIENT_ID` | Persistent subscriber ID, default `solar-dashboard` |
| `SOLAR_WEATHER_API_KEY` | Optional server-side API key for [WeatherAPI forecasts](https://www.weatherapi.com/docs/) in live mode or a demo registry without an archive |

The daemon reports robot status, sectors, diagnostics, detections, cycle summaries, and faults. For live solar readings, register a separate meter that publishes JSON on its configured `<topicPrefix>/telemetry/power` with QoS 1. Use UTC epoch milliseconds for the end of each nonoverlapping interval. The following is an example payload.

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

The dashboard shows available measurements and tracks start, emergency stop, and fault reset. Reset clears a recoverable fault through a boot self-test. The daemon protocol has no pause, resume-in-place, or return-to-base command. Use the local physical emergency stop for immediate intervention.
