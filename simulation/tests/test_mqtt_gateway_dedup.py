"""Tests MQTT gateway deduplication, non-retained commands, 500 ms stale/unknown freshness, and broker outage replay."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

import paho.mqtt.client as mqtt

from simulation.cloud.broker_backend import TelemetryRepository
from simulation.cloud.mqtt_gateway import MqttGateway
from simulation.cloud.mqtt_test_broker import ManagedMqttBroker
from simulation.edge.camera_synth import SyntheticOverheadCamera
from simulation.edge.sim_camera_server import SimCameraSocketServer
from simulation.edge.sim_pico_pty import SimPicoPtyBridge
from simulation.sim.config import SIM_ROOT, load_baseline_config
from simulation.sim.environment import SolarPanelEnvironment
from simulation.sim.physics_3d import GantryPhysics3D
from simulation.sim.pico_sil import PicoFirmwareSIL
from simulation.sim.sensors_actuators import HardwarePlant


CAPSTONE_ROOT = Path(os.environ.get("CAPSTONE_ROOT", "/home/ritwikg/Repository/capstone"))
DAEMON_BIN = CAPSTONE_ROOT / "build" / "solar_edge_daemon"


class TestMqttGatewayDedup(unittest.TestCase):
    def test_native_state_and_latched_flag_cannot_certify_outputs(self) -> None:
        repo = TelemetryRepository()
        self.addCleanup(repo.conn.close)
        gw = MqttGateway(repo)
        repo.create_command_lifecycle("42", "SS-BOT-01", "EMERGENCY_HALT")
        repo.update_command_lifecycle("42", "MQTT_PUBLISHED")
        status = {"command_id": "42", "state": "DISARMED", "estop_latched": True}
        gw._on_message(None, None, SimpleNamespace(
            retain=False, topic="solarsweeper/SS-BOT-01/telemetry/status",
            payload=json.dumps(status).encode(),
        ))
        self.assertEqual(repo.get_command_lifecycle("42")["state"], "MQTT_PUBLISHED")

    def test_dedup_non_retained_and_command_freshness(self) -> None:
        broker = ManagedMqttBroker()
        port = broker.start()
        repo = TelemetryRepository(":memory:")
        gw = MqttGateway(repo, broker_host="127.0.0.1", broker_port=port)
        gw.start()
        try:
            p1 = {"device_id": "SS-BOT-01", "message_id": "msg-100", "state": "Idle"}
            self.assertTrue(repo.insert_daemon_telemetry("SS-BOT-01", "solarsweeper/SS-BOT-01/telemetry/status", p1))
            self.assertFalse(repo.insert_daemon_telemetry("SS-BOT-01", "solarsweeper/SS-BOT-01/telemetry/status", p1))
            self.assertEqual(len(repo.recent_daemon_telemetry("SS-BOT-01", 10)), 1)

            repo.create_command_lifecycle("cmd-unknown-1", "SS-BOT-01", "START_CYCLE", reason="test")
            lc_req = repo.get_command_lifecycle("cmd-unknown-1", stale_after_ms=500)
            self.assertIsNotNone(lc_req)
            self.assertEqual(lc_req["state"], "REQUESTED")
            self.assertEqual(lc_req["freshness"], "FRESH")

            cmd_id = gw.publish_command("SS-BOT-01", "START_CYCLE", start_sector=0)
            lc_fresh = repo.get_command_lifecycle(cmd_id, stale_after_ms=500)
            self.assertIsNotNone(lc_fresh)
            self.assertEqual(lc_fresh["state"], "MQTT_PUBLISHED")
            self.assertEqual(lc_fresh["freshness"], "FRESH")

            received_late: list[bytes] = []
            sub_ready = threading.Event()
            if hasattr(mqtt, "CallbackAPIVersion"):
                late_sub = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="late-sub-check")
            else:
                late_sub = mqtt.Client(client_id="late-sub-check")

            def on_conn(client, userdata, flags, rc, props=None):
                client.subscribe("solarsweeper/SS-BOT-01/commands", qos=1)
                sub_ready.set()

            def on_msg(client, userdata, msg):
                received_late.append(msg.payload)

            late_sub.on_connect = on_conn
            late_sub.on_message = on_msg
            late_sub.connect("127.0.0.1", port, keepalive=10)
            late_sub.loop_start()
            self.assertTrue(sub_ready.wait(timeout=3.0))
            time.sleep(0.2)
            late_sub.loop_stop()
            late_sub.disconnect()
            self.assertEqual(len(received_late), 0, "Command was unexpectedly retained by broker")

            time.sleep(0.40)
            lc_unk = repo.get_command_lifecycle("cmd-unknown-1", stale_after_ms=500)
            self.assertIsNotNone(lc_unk)
            self.assertEqual(lc_unk["freshness"], "STALE")
            self.assertEqual(lc_unk["state"], "UNKNOWN")

            lc_stale = repo.get_command_lifecycle(cmd_id, stale_after_ms=500)
            self.assertIsNotNone(lc_stale)
            self.assertEqual(lc_stale["freshness"], "STALE")
            self.assertEqual(lc_stale["state"], "STALE")
        finally:
            gw.stop()
            broker.stop()

    @unittest.skipUnless(DAEMON_BIN.is_file(), f"solar_edge_daemon not built at {DAEMON_BIN}")
    def test_broker_outage_telemetry_cache_replay(self) -> None:
        cfg = load_baseline_config()
        env = SolarPanelEnvironment(cfg, seed=21)
        phys = GantryPhysics3D(cfg)
        phys.x_mm = phys.left_x_mm = phys.right_x_mm = 5.0
        hw = HardwarePlant(cfg, seed=21)
        pico = PicoFirmwareSIL(cfg, phys, hw, env)
        cam = SyntheticOverheadCamera(cfg, seed=21)

        broker = ManagedMqttBroker()
        port = broker.start()
        repo = TelemetryRepository(":memory:")
        gw = MqttGateway(repo, broker_host="127.0.0.1", broker_port=port)
        gw.start()

        pid = os.getpid()
        pty_link = Path(tempfile.gettempdir()) / f"test_outage_pty_{pid}"
        cam_sock = Path(tempfile.gettempdir()) / f"test_outage_cam_{pid}.sock"
        cache_path = Path(tempfile.gettempdir()) / f"test_outage_cache_{pid}.json"
        cfg_path = Path(tempfile.gettempdir()) / f"test_outage_cfg_{pid}.json"

        pty_bridge = SimPicoPtyBridge(pico, symlink_path=pty_link)
        pty_bridge.start()
        cam_srv = SimCameraSocketServer(cam_sock, cam, env, phys, fps=10.0)
        cam_srv.start()

        daemon_cfg = json.loads((SIM_ROOT / "config" / "daemon.sim.ec01.json").read_text(encoding="utf-8"))
        daemon_cfg["system"]["total_sectors"] = 1
        daemon_cfg["serial"]["device_path"] = str(pty_link)
        daemon_cfg["mqtt"]["broker_port"] = port
        daemon_cfg["mqtt"]["cache_path"] = str(cache_path)
        daemon_cfg["camera"]["sim_socket_path"] = str(cam_sock)
        daemon_cfg["vision"]["gatekeeper_threshold"] = 0.80
        cfg_path.write_text(json.dumps(daemon_cfg, indent=2), encoding="utf-8")

        proc = subprocess.Popen(
            [str(DAEMON_BIN), str(cfg_path), "--no-console"],
            cwd=str(CAPSTONE_ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 12.0
            while time.monotonic() < deadline:
                if any(r["payload"].get("state") == "Idle" for r in repo.recent_daemon_telemetry("SS-BOT-01", 20)):
                    break
                time.sleep(0.1)

            gw.stop()
            broker.stop()
            deadline_cache = time.monotonic() + 8.0
            cached_lines: list[str] = []
            while time.monotonic() < deadline_cache:
                if cache_path.exists():
                    cached_lines = [ln for ln in cache_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
                    if cached_lines:
                        break
                time.sleep(0.2)
            self.assertTrue(cache_path.exists(), "Daemon did not persist TelemetryCache during broker outage")
            self.assertGreater(len(cached_lines), 0, "TelemetryCache is empty during broker outage")
            json.loads(cached_lines[0])

            broker2 = ManagedMqttBroker(port=port)
            broker2.start()
            gw2 = MqttGateway(repo, broker_host="127.0.0.1", broker_port=port)
            gw2.start()
            try:
                before_cnt = len(repo.recent_daemon_telemetry("SS-BOT-01", 200))
                replayed = False
                deadline = time.monotonic() + 12.0
                while time.monotonic() < deadline:
                    if len(repo.recent_daemon_telemetry("SS-BOT-01", 200)) > before_cnt:
                        replayed = True
                        break
                    time.sleep(0.1)
                self.assertTrue(replayed, "Daemon did not replay cached telemetry after broker recovery")
            finally:
                gw2.stop()
                broker2.stop()
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=3.0)
            except subprocess.TimeoutExpired:
                proc.kill()
            if proc.stdout is not None:
                proc.stdout.close()
            cam_srv.stop()
            pty_bridge.stop()
            for p in (cfg_path, cache_path, pty_link, cam_sock):
                if p.exists() or p.is_symlink():
                    p.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
