"""Full-pipeline unit and integration test suite for the SolarSweeper Digital Twin."""
from __future__ import annotations

import hashlib
import io
import json
import sys
import time
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BASELINE_DIR = REPO_ROOT / "design-baseline" / "hardware-v1"
TOOLS_DIR = BASELINE_DIR / "tools"
SIM_DIR = REPO_ROOT / "simulation"

for p in (REPO_ROOT, TOOLS_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

import calculate  # noqa: E402
import protocol as wire_protocol  # noqa: E402

from simulation.cad_assets.export_cad import export_all  # noqa: E402
from simulation.cloud.broker_backend import create_server, make_http_handler  # noqa: E402
from simulation.sim.config import load_baseline_config, validate_telemetry_record  # noqa: E402
from simulation.sim.environment import SolarPanelEnvironment  # noqa: E402
from simulation.sim.physics_3d import GantryPhysics3D  # noqa: E402
from simulation.sim.pico_sil import (  # noqa: E402
    KIND_ACK,
    KIND_NACK,
    OP_ARM_PREPARE,
    OP_HELLO,
    OP_HOME,
    OP_KEEPALIVE,
    OP_ROLLER,
    OP_SESSION_BIND,
    OP_STATUS,
    OP_WET_ZONES,
    PicoFirmwareSIL,
)
from simulation.sim.scenarios import SCENARIO_CATALOGUE, run_scenario_headless  # noqa: E402
from simulation.sim.sensors_actuators import HardwarePlant  # noqa: E402


class TestSolarSweeperFullPipeline(unittest.TestCase):
    """End-to-end verification across baseline integrity, CAD, SIL firmware,
    all 21 engineering/fault scenarios, and Cloud MQTT/SQLite/HTTP backend."""

    def test_read_only_baseline_integrity(self) -> None:
        manifest_path = BASELINE_DIR / "verification" / "package-sha256.json"
        self.assertTrue(manifest_path.is_file(), f"Missing {manifest_path}")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        self.assertGreater(len(manifest), 10)

        for rel_path, expected_sha in manifest.items():
            target = BASELINE_DIR / rel_path
            self.assertTrue(target.is_file(), f"Baseline file missing: {rel_path}")
            actual_sha = hashlib.sha256(target.read_bytes()).hexdigest()
            self.assertEqual(
                actual_sha,
                expected_sha,
                f"Baseline integrity mismatch on {rel_path}",
            )

        # Verify authoritative protocol self-test and round-trip codec in memory
        proto_res = wire_protocol.self_test()
        self.assertTrue(proto_res)

        frame = wire_protocol.encode(OP_HELLO, {"ping": 1}, boot=0, session=0, seq=1, lease=0)
        decoded = wire_protocol.decode(frame)
        self.assertEqual(decoded["opcode"], OP_HELLO)
        self.assertEqual(decoded["payload"], {"ping": 1})

        # Verify analytical calculation matches calculations/results.json without mutating disk
        src, calc_result = calculate.calculate()
        self.assertIsNotNone(src)
        expected_calc = json.loads((BASELINE_DIR / "calculations" / "results.json").read_text(encoding="utf-8"))
        self.assertEqual(calc_result, expected_calc)

    def test_cad_export_and_geometry(self) -> None:
        stats = export_all()
        self.assertEqual(stats["meshes_exported"], 7)
        self.assertTrue(stats["all_watertight"], f"Non-watertight CAD meshes: {stats['mesh_stats']}")

        cad_dir = SIM_DIR / "cad_assets"
        parts = [
            "fixed_frame",
            "solar_panel",
            "moving_bridge",
            "cleaning_head",
            "roller_brush",
            "sync_shaft",
            "applicator_bar",
        ]
        for part in parts:
            self.assertEqual(stats["mesh_stats"][part]["unmatched_half_edges"], 0)
            self.assertTrue((cad_dir / "meshes" / f"{part}.stl").is_file())
            self.assertTrue((cad_dir / "meshes" / f"{part}.obj").is_file())

        manifest = json.loads((cad_dir / "cad_scene_manifest.json").read_text(encoding="utf-8"))
        self.assertIn("parts", manifest)
        self.assertEqual(len(manifest["parts"]), 7)

        # Parse URDF and MuJoCo MJCF XML strictly
        urdf_root = ET.parse(cad_dir / "solarsweeper.urdf").getroot()
        self.assertEqual(urdf_root.tag, "robot")
        mjcf_root = ET.parse(cad_dir / "solarsweeper_mjcf.xml").getroot()
        self.assertEqual(mjcf_root.tag, "mujoco")

        # Confirm Webots world & supervisor files
        self.assertTrue((cad_dir / "webots" / "worlds" / "solarsweeper.wbt").is_file())
        self.assertTrue(
            (cad_dir / "webots" / "controllers" / "solarsweeper_supervisor" / "solarsweeper_supervisor.py").is_file()
        )

    def test_protocol_and_pico_sil_contract(self) -> None:
        cfg = load_baseline_config()
        env = SolarPanelEnvironment(cfg, seed=7)
        phys = GantryPhysics3D(cfg)
        phys.reset(start_x_mm=15.0, head_lifted=True)
        hw = HardwarePlant(cfg, seed=7)
        hw.reset(initial_water_mL=1000.0, battery_soc_pct=95.0)
        pico = PicoFirmwareSIL(cfg, phys, hw, env, commissioning_mode=True)

        # 1. HELLO discovery
        resp = pico.handle_frame(wire_protocol.encode(OP_HELLO, {}, boot=0, session=0, seq=1, lease=0))
        self.assertIsNotNone(resp)
        pkt = wire_protocol.decode(resp)
        self.assertEqual(pkt["kind"], KIND_ACK)
        self.assertEqual(pkt["payload"]["boot"], 1)
        self.assertEqual(pkt["payload"]["proto"], 1)

        # 2. SESSION_BIND
        resp = pico.handle_frame(wire_protocol.encode(OP_SESSION_BIND, {}, boot=1, session=77, seq=1, lease=0))
        pkt = wire_protocol.decode(resp)
        self.assertEqual(pkt["kind"], KIND_ACK)
        self.assertEqual(pkt["payload"]["sess"], 77)

        # 3. ARM_PREPARE + physical GP22 reset edge
        resp = pico.handle_frame(wire_protocol.encode(OP_ARM_PREPARE, {}, boot=1, session=77, seq=2, lease=200))
        self.assertEqual(wire_protocol.decode(resp)["kind"], KIND_ACK)
        self.assertEqual(pico.state, "RESET_PENDING")
        pico.trigger_physical_reset_edge()
        self.assertEqual(pico.state, "READY_UNHOMED")

        # 4. Exact duplicate replay does not extend lease; changed payload -> SEQ_CONFLICT; older seq -> SEQ_OLD
        ka_frame = wire_protocol.encode(OP_KEEPALIVE, {}, boot=1, session=77, seq=3, lease=200)
        resp1 = pico.handle_frame(ka_frame)
        self.assertEqual(wire_protocol.decode(resp1)["kind"], KIND_ACK)
        deadline1 = pico.lease_deadline_ms
        pico.step(0.06)
        resp_replay = pico.handle_frame(ka_frame)
        self.assertEqual(resp_replay, resp1)
        self.assertEqual(pico.lease_deadline_ms, deadline1)

        conflict_frame = wire_protocol.encode(OP_KEEPALIVE, {"x": 1}, boot=1, session=77, seq=3, lease=200)
        pkt_conflict = wire_protocol.decode(pico.handle_frame(conflict_frame))
        self.assertEqual(pkt_conflict["kind"], KIND_NACK)
        self.assertEqual(pkt_conflict["payload"]["err"], "SEQ_CONFLICT")

        old_frame = wire_protocol.encode(OP_KEEPALIVE, {}, boot=1, session=77, seq=2, lease=200)
        pkt_old = wire_protocol.decode(pico.handle_frame(old_frame))
        self.assertEqual(pkt_old["kind"], KIND_NACK)
        self.assertEqual(pkt_old["payload"]["err"], "SEQ_OLD")

        # 5. Paginated STATUS pages 0..3 share latched sample_id and obey <=160 B frame limit
        sample_ids = set()
        for pg in range(4):
            sf = pico.handle_frame(wire_protocol.encode(OP_STATUS, {"page": pg}, boot=1, session=77, seq=4 + pg, lease=0))
            self.assertIsNotNone(sf)
            self.assertLessEqual(len(sf), 160)
            dec = wire_protocol.decode(sf)
            self.assertEqual(dec["kind"], KIND_ACK)
            self.assertEqual(dec["payload"]["pg"], pg)
            sample_ids.add(dec["payload"]["id"])
        self.assertEqual(len(sample_ids), 1)

        # 6. Commissioning interlock rejects roller & wet zones with CALIBRATION
        roller_nack = wire_protocol.decode(
            pico.handle_frame(wire_protocol.encode(OP_ROLLER, {"rpm": 25, "max_ms": 500}, boot=1, session=77, seq=8, lease=200))
        )
        self.assertEqual(roller_nack["kind"], KIND_NACK)
        self.assertEqual(roller_nack["payload"]["err"], "CALIBRATION")

        wet_nack = wire_protocol.decode(
            pico.handle_frame(wire_protocol.encode(OP_WET_ZONES, {"mask": 7, "ms": 500, "cal": "c1"}, boot=1, session=77, seq=9, lease=200))
        )
        self.assertEqual(wet_nack["kind"], KIND_NACK)
        self.assertEqual(wet_nack["payload"]["err"], "CALIBRATION")

        # Validate commissioning telemetry record shape & zero actuator constants
        comm_rec = {
            "schema_version": "ss.hw.v1.ec01",
            "device_uid": pico.device_uid,
            "boot_id": pico.boot_id,
            "session_id": pico.session_id,
            "sample_id": 1,
            "host_received_ns": time.time_ns(),
            "synthetic": True,
            "position_source": "drive_shaft",
            "reference_valid": False,
            "x_actual_um": None,
            "x_estimated_um": 15000,
            "applied_wet_mask": 0,
            "applied_roller_rpm": 0,
            "faults": [],
        }
        self.assertEqual(validate_telemetry_record(comm_rec, cfg.telemetry_schema, enforce_commissioning_zero_actuators=True), [])

        # 7. Lease expiry while active triggers LEASE fault & cuts outputs
        home_ack = wire_protocol.decode(
            pico.handle_frame(wire_protocol.encode(OP_HOME, {}, boot=1, session=77, seq=10, lease=100))
        )
        self.assertEqual(home_ack["kind"], KIND_ACK)
        for _ in range(10):
            pico.step(0.02)
        self.assertEqual(pico.state, "FAULT")
        self.assertIn("LEASE", pico.latched_faults)
        self.assertEqual(pico.cmd_roller_rpm, 0)
        self.assertEqual(pico.cmd_wet_mask, 0)
        self.assertFalse(pico.stepper_enabled)

    def test_all_21_scenarios_end_to_end(self) -> None:
        cfg = load_baseline_config()
        self.assertEqual(len(SCENARIO_CATALOGUE), 21)
        for sid in sorted(SCENARIO_CATALOGUE.keys()):
            spec = SCENARIO_CATALOGUE[sid]
            with self.subTest(scenario_id=sid):
                res = run_scenario_headless(spec, cfg=cfg)
                self.assertTrue(
                    res.passed,
                    f"Scenario {sid} ({spec.name}) failed: {res.reasons} "
                    f"[FSM={res.final_fsm_state}, Pico={res.final_pico_state}, Faults={res.latched_faults}]",
                )

    def test_cloud_http_mqtt_sqlite_integration(self) -> None:
        class _KeepOpenBytesIO(io.BytesIO):
            def close(self) -> None:
                self.flush()

        class _InMemorySocket:
            def __init__(self, raw_req: bytes) -> None:
                self._r = io.BytesIO(raw_req)
                self.w_buf = _KeepOpenBytesIO()

            def makefile(self, mode: str, *args, **kwargs):  # type: ignore[no-untyped-def]
                return self._r if "r" in mode else self.w_buf

            def sendall(self, data: bytes) -> None:
                self.w_buf.write(data)

            def close(self) -> None:
                pass

        server, orch = create_server(host="127.0.0.1", port=0, initial_scenario="SCN-A03")
        handler_cls = make_http_handler(orch)
        self.assertGreater(server.server_address[1], 0)

        try:
            def dispatch_http(raw_req: bytes) -> bytes:
                sock = _InMemorySocket(raw_req)
                handler_cls(sock, ("127.0.0.1", 50000), server)
                raw_resp = sock.w_buf.getvalue()
                header_bytes, _, body = raw_resp.partition(b"\r\n\r\n")
                status_line = header_bytes.splitlines()[0].decode("ascii", errors="replace")
                status_code = int(status_line.split()[1])
                self.assertEqual(status_code, 200, f"HTTP error: {status_line}\n{body[:200]!r}")
                return body

            def http_get(path: str) -> bytes:
                raw_req = f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n".encode("ascii")
                return dispatch_http(raw_req)

            def http_post(path: str, payload: dict) -> dict:
                body_bytes = json.dumps(payload).encode("utf-8")
                raw_req = (
                    f"POST {path} HTTP/1.1\r\n"
                    f"Host: 127.0.0.1\r\n"
                    f"Content-Type: application/json\r\n"
                    f"Content-Length: {len(body_bytes)}\r\n"
                    f"Connection: close\r\n\r\n"
                ).encode("ascii") + body_bytes
                return json.loads(dispatch_http(raw_req).decode("utf-8"))

            # Static HTML/JS/CSS & CAD assets
            self.assertIn(b"SolarSweeper", http_get("/"))
            self.assertGreater(len(http_get("/static/styles.css")), 100)
            self.assertIn(b"WebGL", http_get("/static/app.js"))
            manifest = json.loads(http_get("/cad_assets/cad_scene_manifest.json").decode("utf-8"))
            self.assertEqual(len(manifest["parts"]), 7)
            self.assertIn(b"v ", http_get("/cad_assets/meshes/moving_bridge.obj"))

            # Scenario list & Fleet
            scenarios_json = json.loads(http_get("/api/scenarios").decode("utf-8"))
            self.assertEqual(len(scenarios_json["scenarios"]), 21)
            fleet_json = json.loads(http_get("/api/fleet").decode("utf-8"))
            self.assertGreaterEqual(fleet_json["total_units"], 2)

            # Start live simulation, bump speed, wait for MQTT & SQLite telemetry persistence
            self.assertTrue(http_post("/api/control/speed", {"multiplier": 5.0})["ok"])
            self.assertTrue(http_post("/api/control/start", {})["ok"])

            state_json = {}
            deadline = time.time() + 6.0
            while time.time() < deadline:
                state_json = json.loads(http_get("/api/state").decode("utf-8"))
                if state_json.get("mqtt_published", 0) > 0 and state_json.get("db_records", 0) > 0:
                    break
                time.sleep(0.1)

            self.assertGreater(state_json.get("mqtt_published", 0), 0)
            self.assertGreater(state_json.get("db_records", 0), 0)

            telem_json = json.loads(http_get("/api/telemetry").decode("utf-8"))
            self.assertGreater(len(telem_json["records"]), 0)
            latest_rec = telem_json["records"][-1]
            self.assertEqual(validate_telemetry_record(latest_rec), [])

            # A request/ACK is not a confirmed stop; wait for wire observations.
            stop_reply = http_post("/api/control/estop", {})
            self.assertTrue(stop_reply["ok"])
            self.assertTrue(stop_reply["accepted"])
            self.assertIn(stop_reply["state"], ("EMERGENCY_STOP_PENDING", "EMERGENCY_STOP"))
            if not stop_reply["stop_status"]["outputs_confirmed"]:
                self.assertEqual(stop_reply["state"], "EMERGENCY_STOP_PENDING")
            deadline = time.monotonic() + 3.0
            while time.monotonic() < deadline:
                state_after_estop = json.loads(http_get("/api/state").decode("utf-8"))
                if (state_after_estop["stop_status"]["outputs_confirmed"]
                        and state_after_estop["settling"]["physical_settled"]
                        and state_after_estop["hardware"]["rail12act_mV"] < 1000):
                    break
                time.sleep(0.02)
            self.assertEqual(state_after_estop["fsm_state"], "EMERGENCY_STOP")
            self.assertTrue(state_after_estop["stop_status"]["outputs_confirmed"])
            self.assertFalse(state_after_estop["hardware"]["k1_energized"])
            self.assertLess(state_after_estop["hardware"]["rail12act_mV"], 1000)
            self.assertLessEqual(abs(state_after_estop["physics"]["v_mm_s"]), 0.1)
            self.assertLessEqual(abs(state_after_estop["physics"]["roller_rpm"]), 0.2)
            self.assertTrue(state_after_estop["settling"]["physical_settled"])
        finally:
            orch.stop_background_loop()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
