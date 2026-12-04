"""In-process MQTT broker, SQLite telemetry storage, Fleet Manager, and
multithreaded HTTP API/Dashboard server for the SolarSweeper Digital Twin.
"""
from __future__ import annotations

import json
import math
import mimetypes
import sqlite3
import tempfile
import threading
import time
from collections import deque
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

from simulation.edge.camera_synth import SyntheticOverheadCamera
from simulation.edge.vision import SolarVisionPipeline
from simulation.sim.config import SIM_ROOT, load_baseline_config
from simulation.sim.scenarios import FleetLoad, SCENARIO_CATALOGUE, ScenarioTimeline, build_simulation_stack

DASHBOARD_DIR = Path(__file__).resolve().parent / "dashboard"
CAD_ASSETS_DIR = SIM_ROOT / "cad_assets"
PANEL_IMAGE_ASSETS: dict[str, Path] = {
    "img:dirty": DASHBOARD_DIR / "assets" / "panels" / "dirty_panel.png",
    "img:soiled": DASHBOARD_DIR / "assets" / "panels" / "soiled_panel.png",
    "img:bird_droppings": DASHBOARD_DIR / "assets" / "panels" / "bird_droppings_panel.png",
}
PANEL_STYLES = frozenset(("mono", "poly", "halfcut", "thinfilm", *PANEL_IMAGE_ASSETS))
FAULTS = ("stall", "belt_slip", "roller_jam", "low_water", "leak", "watchdog_hang", "crc_noise", "network_outage")
TERMINAL = ("COMPLETED", "STOPPED", "ERROR", "EMERGENCY_STOP")
NATIVE_STATUS_TIMEOUT_NS = 6_000_000_000


class ControlError(ValueError):
    def __init__(self, message: str, status: HTTPStatus = HTTPStatus.CONFLICT):
        super().__init__(message)
        self.status = status


class InProcessMQTTBroker:
    """Thread-safe publish/subscribe broker matching Mosquitto topic semantics."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: dict[str, list[Callable[[str, dict[str, Any]], None]]] = {}
        self.published_count: int = 0
        self.topic_counts: dict[str, int] = {}

    def subscribe(self, topic_filter: str, cb: Callable[[str, dict[str, Any]], None]) -> None:
        with self._lock:
            self._subscribers.setdefault(topic_filter, []).append(cb)

    def publish(self, topic: str, payload: dict[str, Any]) -> None:
        with self._lock:
            self.published_count += 1
            self.topic_counts[topic] = self.topic_counts.get(topic, 0) + 1
            callbacks: list[Callable[[str, dict[str, Any]], None]] = []
            for filt, cbs in self._subscribers.items():
                if self._matches(filt, topic):
                    callbacks.extend(cbs)
        for cb in callbacks:
            cb(topic, payload)

    @staticmethod
    def _matches(filt: str, topic: str) -> bool:
        f_parts = filt.split("/")
        t_parts = topic.split("/")
        for i, fp in enumerate(f_parts):
            if fp == "#":
                return True
            if i >= len(t_parts):
                return False
            if fp != "+" and fp != t_parts[i]:
                return False
        return len(f_parts) == len(t_parts)


class TelemetryRepository:
    """Thread-safe SQLite storage for telemetry history, jobs, and fleet status."""

    def __init__(self, db_path: Path | str = ":memory:") -> None:
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(str(db_path), check_same_thread=False)
        self.conn.row_factory = sqlite3.Row
        if str(db_path) != ":memory:":
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA synchronous=NORMAL")
        self._init_schema()

    def _init_schema(self) -> None:
        with self._lock:
            cur = self.conn.cursor()
            cur.execute(
                """CREATE TABLE IF NOT EXISTS telemetry_records (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_uid TEXT NOT NULL,
                    sample_id INTEGER NOT NULL,
                    host_received_ns INTEGER NOT NULL,
                    state TEXT NOT NULL,
                    x_estimated_um INTEGER,
                    battery_protected_mV INTEGER,
                    water_ok INTEGER,
                    applied_wet_mask INTEGER,
                    applied_roller_rpm INTEGER,
                    faults_json TEXT NOT NULL,
                    raw_json TEXT NOT NULL
                )"""
            )
            cur.execute(
                """CREATE TABLE IF NOT EXISTS cleaning_jobs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_uid TEXT NOT NULL,
                    scenario_id TEXT NOT NULL,
                    started_at REAL NOT NULL,
                    completed_at REAL,
                    status TEXT NOT NULL,
                    cleanliness_pct REAL,
                    water_used_mL REAL,
                    performance_ratio REAL
                )"""
            )
            cur.execute(
                """CREATE TABLE IF NOT EXISTS daemon_telemetry (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_uid TEXT NOT NULL,
                    message_id TEXT NOT NULL,
                    topic TEXT NOT NULL,
                    received_ns INTEGER NOT NULL,
                    payload_json TEXT NOT NULL,
                    UNIQUE(device_uid, message_id)
                )"""
            )
            cur.execute(
                """CREATE TABLE IF NOT EXISTS daemon_alerts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    device_uid TEXT NOT NULL,
                    message_id TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    code TEXT NOT NULL,
                    message TEXT NOT NULL,
                    received_ns INTEGER NOT NULL,
                    payload_json TEXT NOT NULL,
                    UNIQUE(device_uid, message_id)
                )"""
            )
            cur.execute(
                """CREATE TABLE IF NOT EXISTS command_lifecycle (
                    command_id TEXT PRIMARY KEY,
                    device_uid TEXT NOT NULL,
                    command TEXT NOT NULL,
                    state TEXT NOT NULL,
                    requested_at_ns INTEGER NOT NULL,
                    published_at_ns INTEGER,
                    acked_at_ns INTEGER,
                    outputs_off_at_ns INTEGER,
                    settled_at_ns INTEGER,
                    updated_at_ns INTEGER NOT NULL,
                    reason TEXT
                )"""
            )
            self.conn.commit()

    def insert_telemetry(self, rec: dict[str, Any]) -> None:
        with self._lock:
            self.conn.execute(
                """INSERT INTO telemetry_records (
                    device_uid, sample_id, host_received_ns, state,
                    x_estimated_um, battery_protected_mV, water_ok,
                    applied_wet_mask, applied_roller_rpm, faults_json, raw_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    rec["device_uid"],
                    rec["sample_id"],
                    rec["host_received_ns"],
                    rec.get("state", "UNKNOWN"),
                    rec.get("x_estimated_um"),
                    rec.get("battery_protected_mV"),
                    1 if rec.get("water_ok") else 0,
                    rec.get("applied_wet_mask", 0),
                    rec.get("applied_roller_rpm", 0),
                    json.dumps(rec.get("faults", [])),
                    json.dumps(rec),
                ),
            )
            self.conn.commit()

    def record_job(self, device_uid: str, scenario_id: str, status: str, cleanliness: float, water_mL: float, pr: float) -> None:
        with self._lock:
            self.conn.execute(
                """INSERT INTO cleaning_jobs (
                    device_uid, scenario_id, started_at, completed_at, status,
                    cleanliness_pct, water_used_mL, performance_ratio
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (device_uid, scenario_id, time.time(), time.time(), status, cleanliness, water_mL, pr),
            )
            self.conn.commit()

    def recent_telemetry(self, limit: int = 60) -> list[dict[str, Any]]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT raw_json FROM telemetry_records ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [json.loads(r["raw_json"]) for r in reversed(rows)]

    def count_telemetry(self) -> int:
        with self._lock:
            row = self.conn.execute("SELECT COUNT(*) AS c FROM telemetry_records").fetchone()
        return int(row["c"]) if row else 0

    def list_jobs(self, limit: int = 20) -> list[dict[str, Any]]:
        with self._lock:
            rows = self.conn.execute(
                "SELECT * FROM cleaning_jobs ORDER BY id DESC LIMIT ?", (limit,)
            ).fetchall()
        return [dict(r) for r in rows]

    def insert_daemon_telemetry(self, device_uid: str, topic: str, payload: dict[str, Any]) -> bool:
        msg_id = str(payload.get("message_id") or f"{time.monotonic_ns()}-{uuid4().hex[:8]}")
        now_ns = time.monotonic_ns()
        with self._lock:
            cur = self.conn.execute(
                """INSERT OR IGNORE INTO daemon_telemetry (
                    device_uid, message_id, topic, received_ns, payload_json
                ) VALUES (?, ?, ?, ?, ?)""",
                (device_uid, msg_id, topic, now_ns, json.dumps(payload)),
            )
            self.conn.commit()
            return cur.rowcount > 0

    def insert_daemon_alert(self, device_uid: str, payload: dict[str, Any]) -> bool:
        msg_id = str(payload.get("message_id") or f"{time.monotonic_ns()}-{uuid4().hex[:8]}")
        now_ns = time.monotonic_ns()
        with self._lock:
            cur = self.conn.execute(
                """INSERT OR IGNORE INTO daemon_alerts (
                    device_uid, message_id, severity, code, message, received_ns, payload_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (
                    device_uid,
                    msg_id,
                    str(payload.get("severity", "INFO")),
                    str(payload.get("code", "")),
                    str(payload.get("message", "")),
                    now_ns,
                    json.dumps(payload),
                ),
            )
            self.conn.commit()
            return cur.rowcount > 0

    def create_command_lifecycle(self, command_id: str, device_uid: str, command: str, reason: str = "") -> bool:
        now_ns = time.monotonic_ns()
        with self._lock:
            cursor = self.conn.execute(
                """INSERT OR IGNORE INTO command_lifecycle (
                    command_id, device_uid, command, state, requested_at_ns, updated_at_ns, reason
                ) VALUES (?, ?, ?, 'REQUESTED', ?, ?, ?)""",
                (command_id, device_uid, command, now_ns, now_ns, reason),
            )
            self.conn.commit()
            return cursor.rowcount > 0

    def update_command_lifecycle(self, command_id: str, new_state: str) -> None:
        now_ns = time.monotonic_ns()
        col_map = {
            "MQTT_PUBLISHED": "published_at_ns",
            "DAEMON_ACKED": "acked_at_ns",
            "OUTPUTS_OFF": "outputs_off_at_ns",
            "PHYSICALLY_SETTLED": "settled_at_ns",
        }
        col = col_map.get(new_state)
        with self._lock:
            if col:
                progression = ("REQUESTED", *col_map)
                allowed = progression[:progression.index(new_state)]
                placeholders = ",".join("?" for _ in allowed)
                self.conn.execute(
                    f"UPDATE command_lifecycle SET state = ?, {col} = ?, updated_at_ns = ? "
                    f"WHERE command_id = ? AND state IN ({placeholders})",
                    (new_state, now_ns, now_ns, command_id, *allowed),
                )
            else:
                self.conn.execute(
                    "UPDATE command_lifecycle SET state = ?, updated_at_ns = ? WHERE command_id = ?",
                    (new_state, now_ns, command_id),
                )
            self.conn.commit()

    def get_command_lifecycle(self, command_id: str, stale_after_ms: int = 500) -> dict[str, Any] | None:
        with self._lock:
            row = self.conn.execute(
                "SELECT * FROM command_lifecycle WHERE command_id = ?", (command_id,)
            ).fetchone()
        if row is None:
            return None
        d = dict(row)
        state = d["state"]
        age_ms = (time.monotonic_ns() - int(d["updated_at_ns"])) / 1_000_000.0
        if age_ms > stale_after_ms:
            d["freshness"] = "STALE"
            d["state"] = "STALE" if state != "REQUESTED" else "UNKNOWN"
            return d
        d["freshness"] = "FRESH"
        return d

    def recent_daemon_telemetry(self, device_uid: str | None = None, limit: int = 60) -> list[dict[str, Any]]:
        with self._lock:
            if device_uid:
                rows = self.conn.execute(
                    "SELECT topic, payload_json, received_ns FROM daemon_telemetry WHERE device_uid = ? ORDER BY id DESC LIMIT ?",
                    (device_uid, limit),
                ).fetchall()
            else:
                rows = self.conn.execute(
                    "SELECT topic, payload_json, received_ns FROM daemon_telemetry ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [
            {"topic": r["topic"], "received_ns": r["received_ns"], "payload": json.loads(r["payload_json"])}
            for r in reversed(rows)
        ]

    def recent_daemon_alerts(self, device_uid: str | None = None, limit: int = 40) -> list[dict[str, Any]]:
        with self._lock:
            if device_uid:
                rows = self.conn.execute(
                    "SELECT * FROM daemon_alerts WHERE device_uid = ? ORDER BY id DESC LIMIT ?",
                    (device_uid, limit),
                ).fetchall()
            else:
                rows = self.conn.execute(
                    "SELECT * FROM daemon_alerts ORDER BY id DESC LIMIT ?",
                    (limit,),
                ).fetchall()
        return [dict(r) for r in reversed(rows)]


class DigitalTwinOrchestrator:
    """Runs the live interactive 3D Digital Twin loop and companion simulated fleet."""

    def __init__(self, initial_scenario: str = "SCN-A03", db_path: Path | str = ":memory:",
                 external_daemon: bool = False) -> None:
        self.cfg = load_baseline_config()
        self.external_daemon = external_daemon
        self.broker = InProcessMQTTBroker()
        self.repo = TelemetryRepository(db_path)
        self._lock = threading.RLock()
        self._cache_dir = tempfile.TemporaryDirectory(prefix="solarsweeper-workbench-")
        self._snapshot_publisher = uuid4().hex
        self._snapshot_revision = 0
        self._world_revision = 0

        # Subscribe backend persistence to MQTT telemetry stream
        self.broker.subscribe("solarsweeper/+/telemetry", self._on_mqtt_telemetry)

        self.current_scenario_id = initial_scenario
        self.selected_panel_style = "mono"
        self.running = False
        self.speed_multiplier = 2.0
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._job_logged = False
        self._native_command: tuple[str, int] | None = None

        # Companion fleet sites (simulated virtual devices alongside primary twin SS-BOT-01)
        self.companion_fleet = [
            {"uid": "SS-BOT-02", "site": "Thapar PV Lab - Row A", "state": "IDLE", "pr": 0.96, "battery_V": 12.6, "water_mL": 890, "online": True},
            {"uid": "SS-BOT-03", "site": "Thapar PV Lab - Row B", "state": "DRY_CLEANING", "pr": 0.89, "battery_V": 12.3, "water_mL": 740, "online": True},
            {"uid": "SS-BOT-04", "site": "Rooftop Block C - East", "state": "IDLE", "pr": 0.98, "battery_V": 12.7, "water_mL": 950, "online": True},
            {"uid": "SS-BOT-05", "site": "Rooftop Block C - West", "state": "FAULT", "pr": 0.78, "battery_V": 11.4, "water_mL": 185, "online": True},
            {"uid": "SS-BOT-06", "site": "Field Rig South", "state": "OFFLINE", "pr": 0.91, "battery_V": 12.1, "water_mL": 600, "online": False},
        ]

        self._load_scenario_locked(initial_scenario)

    def _on_mqtt_telemetry(self, topic: str, payload: dict[str, Any]) -> None:
        self.repo.insert_telemetry(payload)

    def _publish_telemetry(self, rec: dict[str, Any]) -> None:
        self.broker.publish(f"solarsweeper/{rec['device_uid']}/telemetry", rec)

    def _load_scenario_locked(self, scenario_id: str) -> None:
        if scenario_id not in SCENARIO_CATALOGUE:
            raise ControlError("Unknown scenario.", HTTPStatus.BAD_REQUEST)
        old_cache = getattr(getattr(self, "daemon", None), "cache_path", None)
        if old_cache is not None:
            old_cache.unlink(missing_ok=True)
        self._world_revision += 1
        spec = SCENARIO_CATALOGUE[scenario_id]
        self.current_scenario_id = spec.scenario_id
        self.spec = spec
        self.selected_panel_style = "mono"
        self.running = False
        self._job_logged = False
        self._world_active = self.external_daemon
        self._world_paused = False
        self._settled_since_s: float | None = None
        self._settled_identity: tuple[int, int] | None = None
        self._sim_s = 0.0
        self._timeline = ScenarioTimeline(spec)
        self._fleet_load: FleetLoad | None = None
        self._fleet_terminal = "COMPLETED"
        self._fleet_outcome: str | None = None
        self._events: deque[dict[str, Any]] = deque(maxlen=60)
        self._last_phase = "IDLE"
        self._next_camera_wall_s = 0.0
        self._cached_cam_fid = -1
        self._cached_cam_b64 = None

        _, self.env, self.phys, self.hw, self.pico, self.daemon = build_simulation_stack(
            spec, cfg=self.cfg, telemetry_callback=self._publish_telemetry,
            cache_path=Path(self._cache_dir.name) / f"world-{self._world_revision}.jsonl",
        )
        self._display_camera = SyntheticOverheadCamera(self.cfg, seed=spec.seed)
        self._preview_vision = SolarVisionPipeline(self.cfg, self._display_camera)

        if getattr(self, "_pty_bridge", None) is not None:
            self._pty_bridge.pico = self.pico
        if getattr(self, "_cam_srv", None) is not None:
            if type(self._cam_srv.camera).__name__ in ("MujocoOverheadCamera", "AsyncMujocoCameraProxy"):
                self.daemon.camera = self._cam_srv.camera
            else:
                self._cam_srv.camera = self.daemon.camera
            self._cam_srv.env = self.env
            self._cam_srv.phys = self.phys

        self._apply_panel_style_locked()
        self._refresh_preview_locked()
        self._event("Loaded " + spec.scenario_id)

    def _refresh_preview_locked(self) -> None:
        rgb = self._display_camera.capture(self.env, self.phys)
        self._preview_camera_b64 = self._display_camera.frame_to_base64_png(rgb)
        self._live_camera_b64 = self._preview_camera_b64
        self._preview_report = self._preview_vision.inspect(rgb, self.phys.x_mm, 0)

    def _event(self, message: str) -> None:
        self._events.append({"time_s": round(self._sim_s, 2), "message": message})

    def _motion_inhibited(self) -> bool:
        return (not self.pico.arm_cmd and not self.pico.stepper_enabled and not self.hw.k1_energized
                and self.hw.rail12act_mV < 1000 and self.pico.cmd_roller_rpm == 0
                and self.pico.cmd_wet_mask == 0 and abs(self.phys.v_mm_s) <= 0.1
                and abs(self.phys.roller_rpm) <= 0.2 and all(flow == 0 for flow in self.hw.pump_flows_mL_s))

    def _native_status(self) -> tuple[str, int]:
        for rec in reversed(self.repo.recent_daemon_telemetry("SS-BOT-01", 80)):
            if (rec["topic"].endswith("telemetry/status")
                    and rec["payload"].get("device_id") == "SS-BOT-01"):
                return str(rec["payload"].get("state", "UNKNOWN")), int(rec["received_ns"])
        return "UNKNOWN", 0

    def health(self) -> dict[str, bool]:
        if not self.external_daemon:
            return {"ready": self._thread is not None and self._thread.is_alive()}
        process = getattr(self, "_native_process", None)
        camera = getattr(self, "_cam_srv", None)
        gateway = getattr(self, "mqtt_gateway", None)
        now = time.monotonic_ns()
        _, status_received = self._native_status()
        checks = {
            "daemon": process is not None and process.poll() is None,
            "camera": bool(camera and camera.latest_capture_ns and now - camera.latest_capture_ns < 1_000_000_000),
            "mqtt": bool(gateway and gateway.connected),
            "status": bool(status_received and now - status_received < NATIVE_STATUS_TIMEOUT_NS),
        }
        return {"ready": all(checks.values()), **checks}

    def _native_stop_status_locked(self, quiet_s: float) -> dict[str, Any]:
        gateway = getattr(self, "mqtt_gateway", None)
        bridge = getattr(self, "_pty_bridge", None)
        record = gateway.active_stop() if gateway and hasattr(gateway, "active_stop") else None
        requested = bool(record or (self._native_command and self._native_command[0] == "EMERGENCY_HALT"))
        acknowledged = bool(record and record["acked_at_ns"] is not None)
        observation = None
        if acknowledged and bridge:
            now = time.monotonic_ns()
            observation = bridge.stop_observation(record["requested_at_ns"], now)
            if observation and record["outputs_off_at_ns"] is None:
                self.repo.update_command_lifecycle(record["command_id"], "OUTPUTS_OFF")
            if observation and quiet_s >= 0.1 - 1e-9 and record["settled_at_ns"] is None:
                self.repo.update_command_lifecycle(record["command_id"], "PHYSICALLY_SETTLED")
        return {
            "requested": requested,
            "request_acknowledged": acknowledged,
            "outputs_confirmed": observation is not None,
            "confirmation": "OUTPUTS_OFF_CONFIRMED" if observation else ("REQUESTED" if requested else "NOT_REQUESTED"),
            "source": "validated_serial_status" if observation else "unconfirmed",
            "observed_at_ms": observation[0] if observation else None,
            "observation_age_ms": observation[1] if observation else None,
            "observation_identity": (
                {"boot_id": str(self.pico.boot_id), "session_id": str(self.pico.session_id)} if observation else None
            ),
            "physical_rest_confirmed": False,
        }

    def _interaction_locked(self) -> dict[str, Any]:
        fsm = self._fleet_outcome or self.daemon.fsm_state
        actions = set()
        explanation = ""
        if self.external_daemon:
            native_state, received_ns = self._native_status()
            phase = "disconnected"
            if getattr(self, "mqtt_gateway", None) is not None:
                actions.add("estop")
            if received_ns and time.monotonic_ns() - received_ns < NATIVE_STATUS_TIMEOUT_NS:
                if self._native_command is not None:
                    command, since = self._native_command
                    if received_ns > since and (
                        command == "START_CYCLE" and native_state.lower() not in ("idle", "offline_idle")
                        or command == "EMERGENCY_HALT" and native_state.lower() in ("error", "hardware_fault")
                    ):
                        self._native_command = None
                    else:
                        phase = "stopping" if command == "EMERGENCY_HALT" else "starting"
                        explanation = "Awaiting native controller evidence. Restart the server to rebuild the native session."
                        if command == "EMERGENCY_HALT":
                            actions.discard("estop")
                        return {"phase": phase, "allowed": sorted(actions), "reason": explanation, "mode": "cpp"}
                ready = self.pico.state in ("DISARMED", "READY_HOMED") and not self.pico.latched_faults
                phase = "idle" if native_state.lower() == "idle" and ready else "running"
                if native_state.lower() in ("error", "hardwarefault", "hardware_fault"):
                    phase = "faulted"
                if phase == "idle" and "estop" in actions:
                    actions.add("start")
            explanation = ("Native mode uses a fixed scenario and realtime clock. "
                           "Restart the server to switch profiles or recover its controller session.")
            return {"phase": phase, "allowed": sorted(actions), "reason": explanation, "mode": "cpp"}

        actions.add("speed")
        fleet = self._fleet_load
        if fsm in ("EMERGENCY_STOP_PENDING", "COMPLETING") or (fleet and fleet.finished and not fleet.settled):
            phase = "stopping"
            explanation = "Waiting for inhibition and fresh stop evidence."
            if not self.daemon.remote_estop_requested:
                actions.add("estop")
        elif self._world_paused:
            phase = "paused"
            actions.update(("resume", "stop", "estop"))
            explanation = "The virtual clock is frozen. Resume or stop before changing the setup."
        elif self.running and fsm not in TERMINAL:
            phase = "running"
            actions.update(("pause", "stop", "estop"))
            if not fleet:
                actions.add("inject_fault")
            explanation = "Stop the active run before changing its scenario or panel."
        else:
            phase = {"IDLE": "idle", "COMPLETED": "completed", "STOPPED": "stopped",
                     "ERROR": "faulted", "EMERGENCY_STOP": "emergency_stopped"}.get(fsm, "running")
            if phase != "emergency_stopped":
                actions.add("estop")
            quiet_since = self._settled_since_s
            rest_observed = phase == "idle" or (quiet_since is not None and self._sim_s - quiet_since >= 0.1 - 1e-9)
            if self._motion_inhibited() and rest_observed and (fleet is None or fleet.settled):
                actions.update(("reset", "load_scenario"))
                if phase == "idle":
                    actions.update(("start", "panel_image"))
                    if self.spec.fleet_stress_nodes == 1:
                        actions.add("inject_fault")
                else:
                    explanation = "Reset or load a scenario to create a fresh run."
            else:
                explanation = "Waiting for the simulated rail and motion to settle."
        return {"phase": phase, "allowed": sorted(actions), "reason": explanation, "mode": "python"}

    def _require_locked(self, action: str) -> None:
        controls = self._interaction_locked()
        if action not in controls["allowed"]:
            raise ControlError(controls["reason"] or f"{action} is unavailable in {controls['phase']}.")

    def _apply_panel_style_locked(self) -> None:
        img_path = PANEL_IMAGE_ASSETS.get(getattr(self, "selected_panel_style", "mono"))
        path_str = str(img_path) if (img_path is not None and img_path.exists()) else None
        for cam in (self.daemon.camera, self._display_camera, getattr(getattr(self, "_cam_srv", None), "camera", None)):
            if cam is not None and hasattr(cam, "set_custom_panel_image"):
                cam.set_custom_panel_image(path_str)

    def set_panel_image(self, style_id: str) -> None:
        with self._lock:
            if style_id not in PANEL_STYLES:
                raise ControlError("Unknown panel style.", HTTPStatus.BAD_REQUEST)
            self._require_locked("panel_image")
            self.selected_panel_style = style_id
            self._apply_panel_style_locked()
            self._refresh_preview_locked()
            self._event("Panel input changed to " + style_id)

    def load_scenario(self, scenario_id: str) -> None:
        with self._lock:
            self._require_locked("load_scenario")
            self._load_scenario_locked(scenario_id)

    def start(self, start_sector: int = 0) -> str | None:
        with self._lock:
            self._require_locked("start")
            self.running = True
            self._world_active = True
            if self.external_daemon:
                return self._send_native_locked("START_CYCLE", start_sector=start_sector)
            elif self.spec.fleet_stress_nodes > 1:
                self._fleet_load = FleetLoad(self.spec.fleet_stress_nodes, self.cfg, self._publish_telemetry)
            else:
                started = self.daemon.start_job(
                    roller_rpm=self.spec.roller_rpm,
                    speed_mm_s=self.spec.speed_mm_s,
                    max_passes=self.spec.max_passes,
                )
                if not started:
                    self._event("Controller rejected start")
                    raise ControlError(self.daemon._last_error_code or "Controller rejected start.")
            self._event("Start requested")
            return None

    def _send_native_locked(self, command: str, start_sector: int = 0) -> str:
        sent_ns = time.monotonic_ns()
        try:
            command_id = self.mqtt_gateway.publish_command("SS-BOT-01", command, start_sector=start_sector)
        except (OSError, RuntimeError) as exc:
            if command == "START_CYCLE":
                self.running = False
            raise ControlError("Native command delivery is unavailable.", HTTPStatus.SERVICE_UNAVAILABLE) from exc
        self._native_command = command, sent_ns
        return command_id

    def pause(self) -> None:
        with self._lock:
            self._require_locked("pause")
            self.running = False
            self._world_paused = True
            self._event("Virtual clock paused")

    def resume(self) -> None:
        with self._lock:
            self._require_locked("resume")
            self._world_paused = False
            self.running = True
            self._event("Virtual clock resumed")

    def stop(self) -> None:
        with self._lock:
            self._require_locked("stop")
            self._world_paused = False
            if self._fleet_load is not None:
                self._fleet_load.stop()
                self._fleet_terminal = "STOPPED"
            else:
                self.daemon.request_stop()
            self._event("Controlled stop requested")

    def reset(self) -> None:
        with self._lock:
            self._require_locked("reset")
            self._load_scenario_locked(self.current_scenario_id)

    def set_speed(self, mult: float) -> None:
        with self._lock:
            self._require_locked("speed")
            if not math.isfinite(mult) or not 0.5 <= mult <= 20.0:
                raise ControlError("Requested speed must be between 0.5× and 20×.", HTTPStatus.BAD_REQUEST)
            self.speed_multiplier = mult

    def trigger_estop(self) -> str | None:
        with self._lock:
            self._require_locked("estop")
            self._world_active = True
            self._world_paused = False
            if self.external_daemon:
                command_id = self._send_native_locked("EMERGENCY_HALT")
                self._event("Native emergency stop sent to broker")
                return command_id
            self._event("Emergency stop requested")
            if self._fleet_load is not None:
                self._fleet_load.stop(emergency=True)
                self._fleet_terminal = "EMERGENCY_STOP"
            self.daemon.trigger_remote_estop()
            self._step_locked(0.02)
            return None

    def inject_fault(self, fault_name: str) -> dict[str, Any]:
        with self._lock:
            if fault_name not in FAULTS:
                raise ControlError("Unknown virtual fault.", HTTPStatus.BAD_REQUEST)
            self._require_locked("inject_fault")
            if fault_name == "stall":
                self.phys.faults.obstacle_x_mm = self.phys.x_mm + 2.0
            elif fault_name == "belt_slip":
                self.phys.left_slip_offset_mm += 9.0
            elif fault_name == "roller_jam":
                self.phys.faults.roller_jammed = True
            elif fault_name == "low_water":
                self.hw.reservoir_mL = 195.0
                self.hw.water_ok = False
            elif fault_name == "leak":
                self.hw.faults.leak_detected = True
            elif fault_name == "watchdog_hang":
                self.hw.faults.watchdog_hang_at_s = self.hw.sim_time_s
            elif fault_name == "crc_noise":
                self.daemon.serial.packet_error_rate = 0.25
            elif fault_name == "network_outage":
                self.daemon.network_outage = not self.daemon.network_outage
            self._event("Virtual fault: " + fault_name)
            return {"injected": fault_name, "network_outage": self.daemon.network_outage}

    def step_once(self, dt_s: float = 0.02) -> None:
        with self._lock:
            self._step_locked(dt_s)

    def _step_locked(self, dt_s: float) -> None:
        spec = self.spec
        if self.external_daemon:
            # The PTY drives the native plant independently of the browser.
            self._sim_s = self.phys.sim_time_s
        else:
            outage_before = self.daemon.network_outage
            self._timeline.advance(dt_s, self.daemon)
            self._sim_s = self._timeline.elapsed_s
            if outage_before != self.daemon.network_outage:
                self._event("Telemetry cache active" if self.daemon.network_outage else "Telemetry link restored")
            self.pico.step(dt_s)
            self.daemon.step()
            if self._fleet_load is not None:
                fleet = self._fleet_load
                if not fleet.settled:
                    fleet.step(dt_s)
                if fleet.settled and not self._job_logged and not self.daemon.remote_estop_requested:
                    failed = (self._fleet_terminal == "COMPLETED"
                              and ((fleet.telemetry_count or 0) < 2000
                                   or any(node.metrics.schema_validation_errors for node in fleet.nodes)))
                    self._fleet_outcome = "ERROR" if failed else self._fleet_terminal
            elif self.running and self._sim_s >= spec.max_sim_s and self.daemon.fsm_state not in TERMINAL:
                self.daemon.request_stop(timeout=True)

        identity = (self.pico.boot_id, self.pico.session_id)
        if identity != self._settled_identity:
            self._settled_since_s = None
            self._settled_identity = identity
        physically_quiet = (abs(self.phys.v_mm_s) <= 0.1 and abs(self.phys.roller_rpm) <= 0.2
                            and all(f == 0 for f in self.hw.pump_flows_mL_s))
        if not physically_quiet:
            self._settled_since_s = None
        elif self._settled_since_s is None:
            self._settled_since_s = self._sim_s

        if self.external_daemon and getattr(self, "_pty_bridge", None) is not None:
            quiet_s = self._sim_s - self._settled_since_s if self._settled_since_s is not None else 0.0
            self._native_stop_status_locked(quiet_s)

        # The display camera is sampled at wall-clock cadence; accelerated physics
        # never waits on a burst of PNGs or overwrites the frame used for perception.
        wall_s = time.monotonic()
        if not self.external_daemon and wall_s >= self._next_camera_wall_s:
            self._next_camera_wall_s = wall_s + 0.2
            rgb = self._display_camera.capture(self.env, self.phys)
            self._live_camera_b64 = self._display_camera.frame_to_base64_png(rgb)

        if self._last_phase != self.daemon.fsm_state:
            self._last_phase = self.daemon.fsm_state
            self._event("Controller: " + self._last_phase.replace("_", " ").lower())
            vision = self.daemon.last_vision
            if self._last_phase == "PARKING" and vision is not None and vision.lens_occlusion_suspected:
                self._event("Camera occluded. Cleaning withheld.")

        if self.daemon.fsm_state == "EMERGENCY_STOP_PENDING":
            self.running = False  # Request pending; do not log a completed stop.
        job_state = self._fleet_outcome or self.daemon.fsm_state
        if job_state in TERMINAL and not self._job_logged:
            self._job_logged = True
            m = self.env.metrics()
            self.repo.record_job(
                device_uid=self.daemon.device_uid,
                scenario_id=self.current_scenario_id,
                status=job_state,
                cleanliness=m["cleanliness_pct"],
                water_mL=m["water_delivered_mL"],
                pr=m["performance_ratio"],
            )
            self.running = False

    def start_background_loop(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True)
        self._thread.start()

    def stop_background_loop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)

    def close(self) -> None:
        self.stop_background_loop()
        self.repo.conn.close()
        self._cache_dir.cleanup()

    def _run_loop(self) -> None:
        budget = 0.0
        while not self._stop_event.is_set():
            with self._lock:
                budget += (1.0 if self.external_daemon else self.speed_multiplier)
                steps = int(budget)
                budget -= steps
            for _ in range(steps):
                with self._lock:
                    if not (self._world_active and not self._world_paused):
                        break
                    self._step_locked(0.02)
            time.sleep(0.02)

    def get_state_payload(self, include_camera: bool = True) -> dict[str, Any]:
        with self._lock:
            # Order dashboard publications independently of wire sequence and simulation time.
            self._snapshot_revision += 1
            identity = (self.pico.boot_id, self.pico.session_id)
            settled_since = self._settled_since_s if self._settled_identity == identity else None
            quiet_s = self._sim_s - settled_since if settled_since is not None else 0.0
            env_m = self.env.metrics()
            phys_s = self.phys.snapshot()
            hw_s = self.hw.snapshot()
            vision_d = (self.daemon.last_vision or self._preview_report).to_dict()
            fsm_state = self.daemon.fsm_state
            fault_code: str | None = self.daemon._last_error_code
            fault_reason: str | None = None
            sim_time_s = self._sim_s
            camera_b64 = self._live_camera_b64 if include_camera else None
            pending_rgb = None
            pending_fid = -1
            pending_cam = None
            stop_status = self.daemon.stop_status()
            if self.external_daemon:
                stop_status = self._native_stop_status_locked(quiet_s)
                sim_time_s = self.phys.sim_time_s
                fsm_state = "UNOBSERVED"
                cam_srv = getattr(self, "_cam_srv", None)
                if include_camera and cam_srv is not None and cam_srv.latest_rgb is not None:
                    fid = cam_srv.latest_frame_id
                    if getattr(self, "_cached_cam_fid", -1) == fid:
                        camera_b64 = getattr(self, "_cached_cam_b64", camera_b64)
                    else:
                        pending_rgb = cam_srv.latest_rgb
                        pending_fid = fid
                        pending_cam = cam_srv.camera
                else:
                    pending_rgb = None
                    pending_fid = -1
                    pending_cam = None
                recs = self.repo.recent_daemon_telemetry("SS-BOT-01", 30)
                latest_det: dict[str, Any] | None = None
                for rec in reversed(recs):
                    if (rec["topic"].endswith("telemetry/status") and rec["payload"].get("device_id") == "SS-BOT-01"
                            and time.monotonic_ns() - int(rec["received_ns"]) < NATIVE_STATUS_TIMEOUT_NS):
                        fsm_state = str(rec["payload"].get("state", fsm_state))
                        break
                if fsm_state.lower() in ("error", "hardware_fault"):
                    alerts = self.repo.recent_daemon_alerts("SS-BOT-01", 1)
                    if alerts:
                        fault_code = alerts[0]["code"]
                        fault_reason = alerts[0]["message"]
                for rec in reversed(recs):
                    if rec["topic"].endswith("telemetry/detections") and time.monotonic_ns() - int(rec["received_ns"]) < 1_500_000_000:
                        latest_det = rec["payload"]
                        break
                    if rec["topic"].endswith("telemetry/clean_result") and not rec["payload"].get("debris_detected", True):
                        latest_det = None
                        break
                if latest_det is not None:
                    prof = latest_det.get("profiling", {})
                    inf_ms = float(prof.get("inference_time_ms", 0.0))
                    dtype = str(latest_det.get("debris_type", "debris"))
                    conf = float(latest_det.get("confidence", 0.0))
                    nozzle = int(latest_det.get("target_nozzle_id", 0))
                    bbox_px = latest_det.get("bbox_px", [0, 0, 0, 0])
                    frame_size = latest_det.get("frame_size", [640, 368])
                    vision_d = {
                        "recommended_action": "WET_CLEAN" if dtype == "dirt" else "DRY_CLEAN",
                        "estimated_dust_level": round(conf, 3),
                        "glare_fraction": 0.0,
                        "wet_zone_mask": (1 << max(0, min(2, nozzle))) if dtype == "dirt" else 0,
                        "inference_latency_ms": inf_ms,
                        "detections": [
                            {
                                "class": dtype,
                                "confidence": conf,
                                "target_nozzle_id": nozzle,
                                "bbox_px": bbox_px,
                                "frame_size": frame_size,
                            }
                        ],
                    }
                else:
                    vision_d = {
                        "recommended_action": "NO CURRENT DETECTION",
                        "estimated_dust_level": None,
                        "glare_fraction": None,
                        "wet_zone_mask": None,
                        "inference_latency_ms": None,
                        "detections": [],
                    }
            payload = {
                "scenario_id": self.current_scenario_id,
                "scenario_name": self.spec.name,
                "scenario_description": self.spec.description,
                "interaction": self._interaction_locked(),
                "events": list(self._events),
                "passes_completed": self.daemon.metrics.passes_completed,
                "telemetry_replayed": self.daemon.metrics.replayed_telemetry_count,
                "serial_noise_rate": self.daemon.serial.packet_error_rate if not self.external_daemon else None,
                "serial_retries": self.daemon.serial.retries if not self.external_daemon else None,
                "fleet_workload": ({"nodes": len(self._fleet_load.nodes),
                    "messages": self._fleet_load.telemetry_count if self._fleet_load.finished
                        else sum(node.metrics.telemetry_count for node in self._fleet_load.nodes),
                    "sample_s": min(self._fleet_load.elapsed_s, FleetLoad.WINDOW_S),
                    "settled": self._fleet_load.settled} if self._fleet_load is not None else None),
                "running": self.running,
                "physics_clock_running": self._world_active and not self._world_paused,
                "world_paused": self._world_paused,
                "safety_snapshot": {
                    "publisher": self._snapshot_publisher,
                    "revision": self._snapshot_revision,
                    "world": self._world_revision,
                    # Preserve full u64 identity through JavaScript JSON parsing.
                    "boot_id": str(identity[0]),
                    "session_id": str(identity[1]),
                },
                "stop_status": stop_status,
                "settling": {
                    "source": "simulated_plant_truth",
                    "physical_settled": quiet_s >= 0.1 - 1e-9,
                    "quiet_for_ms": round(quiet_s * 1000),
                    "limits": {"speed_mm_s": 0.1, "roller_rpm": 0.2, "duration_ms": 100},
                    "physical_hardware_validated": False,
                },
                "speed_multiplier": self.speed_multiplier,
                "sim_time_s": round(sim_time_s, 2),
                "fsm_state": fsm_state,
                "fault_code": fault_code,
                "fault_reason": fault_reason,
                "pico_state": self.pico.state,
                "boot_id": self.pico.boot_id,
                "session_id": self.pico.session_id,
                "seq": self.daemon.seq,
                "lease_remaining_ms": max(0, self.pico.lease_deadline_ms - self.pico.uptime_ms),
                "latched_faults": sorted(self.pico.latched_faults.keys()),
                "network_outage": self.daemon.network_outage,
                "offline_cached": len(self.daemon.offline_buffer),
                "mqtt_published": self.broker.published_count,
                "db_records": self.repo.count_telemetry(),
                "physics": phys_s,
                "hardware": hw_s,
                "environment": env_m,
                "heatmap": self.env.to_heatmap_payload(),
                "vision": vision_d,
                "telemetry": self.daemon.last_telemetry,
                "cmd_wet_mask": self.pico.cmd_wet_mask,
                "panel_style": self.selected_panel_style,
                "camera_b64": camera_b64,
            }
        if self.external_daemon and pending_rgb is not None and pending_cam is not None:
            encoded = pending_cam.frame_to_base64_png(pending_rgb)
            self._cached_cam_b64 = encoded
            self._cached_cam_fid = pending_fid
            payload["camera_b64"] = encoded
        return payload

    def get_camera_png_bytes(self, inspection: bool = False, world: int | None = None,
                             inspected_at: int | None = None) -> bytes | None:
        import base64
        if world is not None and world != self._world_revision:
            return None
        encoded: str | None = None
        if self.external_daemon:
            cam_srv = getattr(self, "_cam_srv", None)
            if cam_srv is not None and cam_srv.latest_rgb is not None:
                fid = cam_srv.latest_frame_id
                if getattr(self, "_cached_cam_fid", -1) == fid and getattr(self, "_cached_cam_b64", None):
                    encoded = self._cached_cam_b64
                else:
                    encoded = cam_srv.camera.frame_to_base64_png(cam_srv.latest_rgb)
                    self._cached_cam_b64 = encoded
                    self._cached_cam_fid = fid
        else:
            with self._lock:
                if world is not None and world != self._world_revision:
                    return None
                if inspection and inspected_at is not None and (
                    (self.daemon.last_vision or self._preview_report).timestamp_ms != inspected_at
                ):
                    return None
                encoded = (self.daemon.last_camera_b64 or self._preview_camera_b64) if inspection else self._live_camera_b64
        if not encoded:
            return None
        if "," in encoded:
            encoded = encoded.split(",", 1)[1]
        return base64.b64decode(encoded)

    def get_fleet_payload(self) -> dict[str, Any]:
        with self._lock:
            m = self.env.metrics()
            hw_s = self.hw.snapshot()
            primary = {
                "uid": self.daemon.device_uid,
                "site": "Digital Twin Bench - HW-V1-A",
                "state": self.daemon.fsm_state,
                "pr": m["performance_ratio"],
                "battery_V": round(hw_s["battery_protected_mV"] / 1000.0, 2),
                "water_mL": round(hw_s["reservoir_mL"], 1),
                "online": not self.daemon.network_outage,
                "synthetic": True,
            }
            if self._fleet_load is not None:
                fleet = [{"uid": node.device_uid, "site": "EC01 virtual workload", "state": node.fsm_state,
                          "pr": node.env.metrics()["performance_ratio"],
                          "battery_V": round(node.pico.hw.battery_protected_mV / 1000.0, 2),
                          "water_mL": round(node.pico.hw.reservoir_mL, 1),
                          "online": not node.network_outage, "synthetic": True}
                         for node in self._fleet_load.nodes]
            else:
                fleet = [primary] + [{**unit, "illustrative": True} for unit in self.companion_fleet]
        online_cnt = sum(1 for u in fleet if u["online"])
        avg_pr = sum(u["pr"] for u in fleet) / max(len(fleet), 1)
        return {
            "total_units": len(fleet),
            "online_units": online_cnt,
            "avg_pr": round(avg_pr, 3),
            "units": fleet,
            "jobs": self.repo.list_jobs(15),
        }


def make_http_handler(orchestrator: DigitalTwinOrchestrator) -> type[BaseHTTPRequestHandler]:
    """Build HTTP handler bound to the DigitalTwinOrchestrator instance."""

    class DashboardHandler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return  # Suppress noisy stdout access logs

        def _send_json(self, data: Any, status: int = 200) -> None:
            body = json.dumps(data).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def _read_json_body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0:
                return {}
            raw = self.rfile.read(length)
            body = json.loads(raw.decode("utf-8"))
            if not isinstance(body, dict):
                raise ControlError("Expected a JSON object.", HTTPStatus.BAD_REQUEST)
            return body

        def _serve_static(self, base_dir: Path, rel_path: str) -> None:
            target = (base_dir / rel_path.lstrip("/")).resolve()
            if not target.is_relative_to(base_dir.resolve()) or not target.is_file():
                self.send_error(HTTPStatus.NOT_FOUND, "File not found")
                return
            mime, _ = mimetypes.guess_type(str(target))
            data = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mime or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            try:
                self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path

            if path == "/" or path == "/index.html":
                self._serve_static(DASHBOARD_DIR, "index.html")
            elif path.startswith("/static/"):
                self._serve_static(DASHBOARD_DIR, path[len("/static/"):])
            elif path.startswith("/cad_assets/"):
                self._serve_static(CAD_ASSETS_DIR, path[len("/cad_assets/"):])
            elif path == "/healthz":
                health = orchestrator.health()
                self._send_json(health, HTTPStatus.OK if health["ready"] else HTTPStatus.SERVICE_UNAVAILABLE)
            elif path == "/api/state":
                qs = parse_qs(parsed.query)
                hdr_cam = self.headers.get("X-Include-Camera", "1")
                inc_cam = qs.get("include_camera", [hdr_cam])[0] != "0"
                self._send_json(orchestrator.get_state_payload(include_camera=inc_cam))
            elif path == "/api/camera":
                qs = parse_qs(parsed.query)
                world = qs.get("world", [""])[0]
                at = qs.get("at", [""])[0]
                png = orchestrator.get_camera_png_bytes(inspection=qs.get("view") == ["inspection"],
                                                        world=int(world) if world.isdecimal() else None,
                                                        inspected_at=int(at) if at.isdecimal() else None)
                if png is None:
                    self.send_response(HTTPStatus.NO_CONTENT)
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                else:
                    self.send_response(200)
                    self.send_header("Content-Type", "image/png")
                    self.send_header("Content-Length", str(len(png)))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    try:
                        self.wfile.write(png)
                    except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                        pass
            elif path == "/api/scenarios":
                items = [
                    {
                        "id": s.scenario_id,
                        "group": s.group,
                        "name": s.name,
                        "description": s.description,
                    }
                    for s in SCENARIO_CATALOGUE.values()
                ]
                self._send_json({"scenarios": items})
            elif path == "/api/fleet":
                self._send_json(orchestrator.get_fleet_payload())
            elif path == "/api/telemetry":
                self._send_json({"records": orchestrator.repo.recent_telemetry(40)})
            elif path.startswith("/api/robots/"):
                parts = [p for p in path.split("/") if p]
                if len(parts) == 5 and parts[3] == "commands":
                    rec = orchestrator.repo.get_command_lifecycle(parts[4])
                    if rec is None:
                        self.send_error(HTTPStatus.NOT_FOUND, "Command not found")
                    else:
                        self._send_json(rec)
                elif len(parts) == 4 and parts[3] == "telemetry":
                    robot_id = parts[2]
                    self._send_json({
                        "device_uid": robot_id,
                        "telemetry": orchestrator.repo.recent_daemon_telemetry(robot_id, 60),
                        "alerts": orchestrator.repo.recent_daemon_alerts(robot_id, 40),
                    })
                else:
                    self.send_error(HTTPStatus.NOT_FOUND, "Unknown robot endpoint")
            else:
                self.send_error(HTTPStatus.NOT_FOUND, "Unknown endpoint")

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            try:
                body = self._read_json_body()
                with orchestrator._lock:
                    result = self._control(path, body)
                self._send_json(result)
            except ControlError as exc:
                self._send_json({"ok": False, "error": str(exc)}, exc.status)
            except (ValueError, TypeError, OverflowError, UnicodeDecodeError):
                self._send_json({"ok": False, "error": "Invalid control request."}, HTTPStatus.BAD_REQUEST)

        def _control(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
            action = path.removeprefix("/api/control/")
            if not path.startswith("/api/control/"):
                if path != "/api/robots/SS-BOT-01/commands":
                    raise ControlError("Unknown control endpoint.", HTTPStatus.NOT_FOUND)
                if not orchestrator.external_daemon:
                    raise ControlError("The native MQTT gateway is unavailable.", HTTPStatus.SERVICE_UNAVAILABLE)
                command = body.get("command")
                if command == "START_CYCLE":
                    sector = body.get("start_sector", 0)
                    if type(sector) is not int or not 0 <= sector < 6:
                        raise ControlError("Invalid native start sector.", HTTPStatus.BAD_REQUEST)
                    command_id = orchestrator.start(start_sector=sector)
                elif command == "EMERGENCY_HALT":
                    command_id = orchestrator.trigger_estop()
                else:
                    raise ControlError("Unsupported native workbench command.", HTTPStatus.BAD_REQUEST)
                return {"ok": True, "command_id": command_id, "device_uid": "SS-BOT-01", "command": command}

            # A delayed command from an old browser view cannot mutate a new virtual world.
            if action != "estop" and "world" in body and body["world"] != orchestrator._world_revision:
                raise ControlError("The scenario changed. Refresh the current state before trying again.")

            simple = {"start": orchestrator.start, "pause": orchestrator.pause, "resume": orchestrator.resume,
                      "stop": orchestrator.stop, "reset": orchestrator.reset}
            if action in simple:
                command_id = simple[action]()
                return {"ok": True, "command_id": command_id}
            if action == "load_scenario":
                orchestrator.load_scenario(str(body.get("scenario_id", "")))
                return {"ok": True, "scenario_id": orchestrator.current_scenario_id}
            if action == "speed":
                orchestrator.set_speed(float(body.get("multiplier")))
                return {"ok": True, "multiplier": orchestrator.speed_multiplier}
            if action == "estop":
                command_id = orchestrator.trigger_estop()
                return {"ok": True, "accepted": True, "command_id": command_id,
                        "state": orchestrator.daemon.fsm_state, "stop_status": orchestrator.daemon.stop_status()}
            if action == "inject_fault":
                return {"ok": True, **orchestrator.inject_fault(str(body.get("fault", "")))}
            if action == "panel_image":
                orchestrator.set_panel_image(str(body.get("style", "")))
                return {"ok": True, "panel_style": orchestrator.selected_panel_style}
            raise ControlError("Unknown control endpoint.", HTTPStatus.NOT_FOUND)

    return DashboardHandler


def create_server(host: str = "127.0.0.1", port: int = 8080, initial_scenario: str = "SCN-A03",
                  external_daemon: bool = False) -> tuple[ThreadingHTTPServer, DigitalTwinOrchestrator]:
    """Create and return the live HTTP server and DigitalTwinOrchestrator."""
    orch = DigitalTwinOrchestrator(initial_scenario=initial_scenario, external_daemon=external_daemon)
    orch.start_background_loop()
    server = ThreadingHTTPServer((host, port), make_http_handler(orch))
    return server, orch
