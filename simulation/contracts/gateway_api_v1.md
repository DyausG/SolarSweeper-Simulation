# Gateway API v1 Contract

## MQTT Topics
- **Inbound Commands (non-retained, QoS 1 / QoS 2 for `EMERGENCY_HALT`):** `solarsweeper/{device_uid}/commands`
  - Payload: `{"command": "START_CYCLE" | "EMERGENCY_HALT" | "CLEAR_FAULT", "command_id": "<u64_decimal_str>", "run_id": "<str>", "start_sector": 0, "reason": "<str>"}`
- **Outbound Telemetry:** `solarsweeper/{device_uid}/telemetry/{status,clean_result,alert,detections,cycle_summary}`
  - All `u64` IDs (`command_id`, `frame_id`, `boot`, `session`) are serialized as decimal strings or JSON integers safe in Python/C++ and returned as decimal strings over REST.

## HTTP REST Endpoints (`broker_backend.py`)
- `POST /api/robots/{id}/commands` -> publishes non-retained MQTT command, creates `command_lifecycle` row, returns `{"ok": true, "command_id": "<str>", "device_uid": "<id>", "command": "<cmd>"}`.
- `GET /api/robots/{id}/commands/{cmd_id}` -> returns lifecycle state (`REQUESTED` -> `MQTT_PUBLISHED` -> `DAEMON_ACKED` -> `OUTPUTS_OFF` -> `PHYSICALLY_SETTLED`, or `STALE`/`UNKNOWN` after `500 ms`).
- `GET /api/robots/{id}/telemetry` -> returns recent `daemon_telemetry` and `daemon_alerts` rows for `{id}`.
