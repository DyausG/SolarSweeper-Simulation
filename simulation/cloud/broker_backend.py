"""In-process MQTT broker, SQLite telemetry storage, Fleet Manager, and
multithreaded HTTP API/Dashboard server for the SolarSweeper Digital Twin.
"""
from __future__ import annotations

import json
import mimetypes
import sqlite3
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse
from uuid import uuid4

from simulation.sim.config import SIM_ROOT, load_baseline_config
from simulation.sim.scenarios import SCENARIO_CATALOGUE, ScenarioSpec, build_simulation_stack

DASHBOARD_DIR = Path(__file__).resolve().parent / "dashboard"
CAD_ASSETS_DIR = SIM_ROOT / "cad_assets"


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

    def create_command_lifecycle(self, command_id: str, device_uid: str, command: str, reason: str = "") -> None:
        now_ns = time.monotonic_ns()
        with self._lock:
            self.conn.execute(
                """INSERT OR REPLACE INTO command_lifecycle (
                    command_id, device_uid, command, state, requested_at_ns, updated_at_ns, reason
                ) VALUES (?, ?, ?, 'REQUESTED', ?, ?, ?)""",
                (command_id, device_uid, command, now_ns, now_ns, reason),
            )
            self.conn.commit()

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
                self.conn.execute(
                    f"UPDATE command_lifecycle SET state = ?, {col} = ?, updated_at_ns = ? WHERE command_id = ?",
                    (new_state, now_ns, now_ns, command_id),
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
        if state not in ("PHYSICALLY_SETTLED", "OUTPUTS_OFF", "DAEMON_ACKED"):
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
        self._lock = threading.Lock()
        self._snapshot_publisher = uuid4().hex
        self._snapshot_revision = 0
        self._world_revision = 0

        # Subscribe backend persistence to MQTT telemetry stream
        self.broker.subscribe("solarsweeper/+/telemetry", self._on_mqtt_telemetry)

        self.current_scenario_id = initial_scenario
        self.running = False
        self.speed_multiplier = 2.0
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._job_logged = False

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
        self._world_revision += 1
        spec = SCENARIO_CATALOGUE.get(scenario_id, SCENARIO_CATALOGUE["SCN-A03"])
        self.current_scenario_id = spec.scenario_id
        self.spec = spec
        self.running = False
        self._job_logged = False
        self._world_active = False
        self._world_paused = False
        self._settled_since_s: float | None = None
        self._settled_identity: tuple[int, int] | None = None
        self._sim_s = 0.0
        self._freeze_fired = False
        self._estop_fired = False
        self._outage_started = False
        self._outage_ended = False

        _, self.env, self.phys, self.hw, self.pico, self.daemon = build_simulation_stack(
            spec, cfg=self.cfg, telemetry_callback=self._publish_telemetry
        )
        # Render initial camera frame for dashboard visibility even before start
        rgb = self.daemon.camera.capture(self.env, self.phys)
        self.daemon.last_camera_b64 = self.daemon.camera.frame_to_base64_png(rgb)
        self.daemon.last_vision = self.daemon.vision.inspect(rgb, self.phys.x_mm, 0)

    def load_scenario(self, scenario_id: str) -> None:
        with self._lock:
            self._load_scenario_locked(scenario_id)

    def start(self) -> None:
        with self._lock:
            if self.daemon.fsm_state in ("IDLE", "COMPLETED"):
                if self.daemon.fsm_state == "COMPLETED":
                    self._load_scenario_locked(self.current_scenario_id)
                self.daemon.start_job(
                    roller_rpm=self.spec.roller_rpm,
                    speed_mm_s=self.spec.speed_mm_s,
                    max_passes=self.spec.max_passes,
                )
            self.running = True
            self._world_active = True
            self._world_paused = False

    def pause(self) -> None:
        with self._lock:
            self.running = False
            # Explicit user debug world-pause is distinct from terminal jobs.
            self._world_paused = True

    def reset(self) -> None:
        with self._lock:
            self._load_scenario_locked(self.current_scenario_id)

    def set_speed(self, mult: float) -> None:
        with self._lock:
            self.speed_multiplier = max(0.5, min(20.0, float(mult)))

    def trigger_estop(self) -> None:
        with self._lock:
            self._world_active = True
            self._world_paused = False
            self.daemon.trigger_remote_estop()
            self.pico.step(0.02)
            self.daemon.step()

    def inject_fault(self, fault_name: str) -> dict[str, Any]:
        with self._lock:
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
            return {"injected": fault_name, "network_outage": self.daemon.network_outage}

    def step_once(self, dt_s: float = 0.02) -> None:
        with self._lock:
            self._step_locked(dt_s)

    def _step_locked(self, dt_s: float) -> None:
        self._sim_s += dt_s
        spec = self.spec
        if not self._freeze_fired and spec.daemon_freeze_at_s is not None and self._sim_s >= spec.daemon_freeze_at_s:
            self._freeze_fired = True
            self.daemon.daemon_frozen_until_ms = self.pico.uptime_ms + spec.daemon_freeze_ms
        if not self._estop_fired and spec.remote_estop_at_s is not None and self._sim_s >= spec.remote_estop_at_s:
            self._estop_fired = True
            self.daemon.trigger_remote_estop()
        if spec.network_outage_at_s is not None:
            if not self._outage_started and self._sim_s >= spec.network_outage_at_s:
                self._outage_started = True
                self.daemon.network_outage = True
            if self._outage_started and not self._outage_ended and self._sim_s >= (spec.network_outage_at_s + spec.network_outage_duration_s):
                self._outage_ended = True
                self.daemon.network_outage = False

        if not self.external_daemon:
            self.pico.step(dt_s)
            self.daemon.step()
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

        # Refresh synthetic camera frame at ~5 Hz for live UI inspection
        if int(round(self._sim_s * 50)) % 10 == 0:
            rgb = self.daemon.camera.capture(self.env, self.phys)
            self.daemon.last_camera_b64 = self.daemon.camera.frame_to_base64_png(rgb)

        if self.daemon.fsm_state == "EMERGENCY_STOP_PENDING":
            self.running = False  # Request pending; do not log a completed stop.
        if self.daemon.fsm_state in ("COMPLETED", "ERROR", "EMERGENCY_STOP") and not self._job_logged:
            self._job_logged = True
            m = self.env.metrics()
            self.repo.record_job(
                device_uid=self.daemon.device_uid,
                scenario_id=self.current_scenario_id,
                status=self.daemon.fsm_state,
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

    def _run_loop(self) -> None:
        while not self._stop_event.is_set():
            with self._lock:
                advance_world = self._world_active and not self._world_paused
                mult = self.speed_multiplier
            if advance_world:
                steps = max(1, int(round(mult)))
                with self._lock:
                    for _ in range(steps):
                        if self._world_active and not self._world_paused:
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
            vision_d = self.daemon.last_vision.to_dict() if self.daemon.last_vision else None
            payload = {
                "scenario_id": self.current_scenario_id,
                "scenario_name": self.spec.name,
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
                "stop_status": self.daemon.stop_status(),
                "settling": {
                    "source": "simulated_plant_truth",
                    "physical_settled": quiet_s >= 0.1 - 1e-9,
                    "quiet_for_ms": round(quiet_s * 1000),
                    "limits": {"speed_mm_s": 0.1, "roller_rpm": 0.2, "duration_ms": 100},
                    "physical_hardware_validated": False,
                },
                "speed_multiplier": self.speed_multiplier,
                "sim_time_s": round(self._sim_s, 2),
                "fsm_state": self.daemon.fsm_state,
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
                "camera_b64": self.daemon.last_camera_b64 if include_camera else None,
            }
        return payload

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
        fleet = [primary] + list(self.companion_fleet)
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
            self.wfile.write(body)

        def _read_json_body(self) -> dict[str, Any]:
            length = int(self.headers.get("Content-Length", "0"))
            if length <= 0:
                return {}
            raw = self.rfile.read(length)
            return json.loads(raw.decode("utf-8"))

        def _serve_static(self, base_dir: Path, rel_path: str) -> None:
            target = (base_dir / rel_path.lstrip("/")).resolve()
            if not str(target).startswith(str(base_dir.resolve())) or not target.is_file():
                self.send_error(HTTPStatus.NOT_FOUND, "File not found")
                return
            mime, _ = mimetypes.guess_type(str(target))
            data = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", mime or "application/octet-stream")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path

            if path == "/" or path == "/index.html":
                self._serve_static(DASHBOARD_DIR, "index.html")
            elif path.startswith("/static/"):
                self._serve_static(DASHBOARD_DIR, path[len("/static/"):])
            elif path.startswith("/cad_assets/"):
                self._serve_static(CAD_ASSETS_DIR, path[len("/cad_assets/"):])
            elif path == "/api/state":
                self._send_json(orchestrator.get_state_payload(include_camera=True))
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
            parsed = urlparse(self.path)
            path = parsed.path
            body = self._read_json_body()

            if path == "/api/control/load_scenario":
                sid = str(body.get("scenario_id", "SCN-A03"))
                orchestrator.load_scenario(sid)
                self._send_json({"ok": True, "scenario_id": sid})
            elif path == "/api/control/start":
                orchestrator.start()
                self._send_json({"ok": True})
            elif path == "/api/control/pause":
                orchestrator.pause()
                self._send_json({"ok": True})
            elif path == "/api/control/reset":
                orchestrator.reset()
                self._send_json({"ok": True})
            elif path == "/api/control/speed":
                orchestrator.set_speed(float(body.get("multiplier", 2.0)))
                self._send_json({"ok": True, "multiplier": orchestrator.speed_multiplier})
            elif path == "/api/control/estop":
                orchestrator.trigger_estop()
                status = orchestrator.get_state_payload(include_camera=False)
                self._send_json({"ok": True, "accepted": True, "state": status["fsm_state"],
                                 "stop_status": status["stop_status"]})
            elif path == "/api/control/inject_fault":
                res = orchestrator.inject_fault(str(body.get("fault", "")))
                self._send_json(res)
            elif path.startswith("/api/robots/") and path.endswith("/commands"):
                parts = [p for p in path.split("/") if p]
                if len(parts) == 4:
                    robot_id = parts[2]
                    gw = getattr(orchestrator, "mqtt_gateway", None)
                    if gw is None:
                        self.send_error(HTTPStatus.SERVICE_UNAVAILABLE, "MQTT gateway not attached")
                        return
                    cmd = str(body.get("command", "START_CYCLE"))
                    start_sector = int(body.get("start_sector", 0))
                    reason = str(body.get("reason", "http_api"))
                    cmd_id = gw.publish_command(robot_id, cmd, start_sector=start_sector, reason=reason)
                    self._send_json({"ok": True, "command_id": cmd_id, "device_uid": robot_id, "command": cmd})
                else:
                    self.send_error(HTTPStatus.NOT_FOUND, "Unknown robot command endpoint")
            else:
                self.send_error(HTTPStatus.NOT_FOUND, "Unknown POST endpoint")

    return DashboardHandler


def create_server(host: str = "127.0.0.1", port: int = 8080, initial_scenario: str = "SCN-A03",
                  external_daemon: bool = False) -> tuple[ThreadingHTTPServer, DigitalTwinOrchestrator]:
    """Create and return the live HTTP server and DigitalTwinOrchestrator."""
    orch = DigitalTwinOrchestrator(initial_scenario=initial_scenario, external_daemon=external_daemon)
    orch.start_background_loop()
    server = ThreadingHTTPServer((host, port), make_http_handler(orch))
    return server, orch
