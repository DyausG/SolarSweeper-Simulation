"""End-to-end integration test: C++ solar_edge_daemon + sim_pico_pty + MQTT + MqttGateway."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path

from simulation.cloud.broker_backend import TelemetryRepository
from simulation.cloud.mqtt_gateway import MqttGateway
from simulation.cloud.mqtt_test_broker import ManagedMqttBroker
from simulation.edge.camera_synth import SyntheticOverheadCamera
from simulation.edge.sim_camera_server import SimCameraSocketServer
from simulation.edge.sim_pico_pty import SimPicoPtyBridge
from simulation.sim.config import SIM_ROOT, load_baseline_config
from simulation.sim.environment import PatchSpec, SolarPanelEnvironment
from simulation.sim.physics_3d import GantryPhysics3D
from simulation.sim.pico_sil import PicoFirmwareSIL
from simulation.sim.sensors_actuators import HardwarePlant


CAPSTONE_ROOT = Path(os.environ.get("CAPSTONE_ROOT", "/home/ritwikg/Repository/capstone"))
DAEMON_BIN = CAPSTONE_ROOT / "build" / "solar_edge_daemon"


@unittest.skipUnless(DAEMON_BIN.is_file(), f"solar_edge_daemon not built at {DAEMON_BIN}")
class TestCppDaemonLoop(unittest.TestCase):
    def test_start_cycle_clean_and_emergency_halt_lifecycle(self) -> None:
        cfg = load_baseline_config()
        env = SolarPanelEnvironment(cfg, seed=7)
        env.reset(uniform_dust=0.75, patches=[PatchSpec(x_mm=520.0, y_mm=315.0, radius_mm=50.0, stubborn=0.9)])
        phys = GantryPhysics3D(cfg)
        phys.x_mm = phys.left_x_mm = phys.right_x_mm = 5.0
        hw = HardwarePlant(cfg, seed=7)
        pico = PicoFirmwareSIL(cfg, phys, hw, env, device_uid="PICO-SS-TEST")
        cam = SyntheticOverheadCamera(cfg, seed=7)

        broker = ManagedMqttBroker()
        mqtt_port = broker.start()
        repo = TelemetryRepository(":memory:")
        gw = MqttGateway(repo, broker_host="127.0.0.1", broker_port=mqtt_port)
        gw.start()

        pid = os.getpid()
        pty_link = Path(tempfile.gettempdir()) / f"test_pico_pty_{pid}"
        cam_sock = Path(tempfile.gettempdir()) / f"test_sim_cam_{pid}.sock"
        cache_path = Path(tempfile.gettempdir()) / f"test_daemon_cache_{pid}.json"
        cfg_path = Path(tempfile.gettempdir()) / f"test_daemon_cfg_{pid}.json"

        plant_lock = threading.Lock()
        pty_bridge = SimPicoPtyBridge(pico, symlink_path=pty_link, lock=plant_lock)
        pty_bridge.start()
        cam_srv = SimCameraSocketServer(cam_sock, cam, env, phys, fps=10.0)
        cam_srv.start()

        daemon_cfg = json.loads((SIM_ROOT / "config" / "daemon.sim.ec01.json").read_text(encoding="utf-8"))
        daemon_cfg["system"].update(total_sectors=2, operation_mode="sector_stepped", time_scale=1.0)
        daemon_cfg["serial"]["device_path"] = str(pty_link)
        daemon_cfg["mqtt"]["broker_port"] = mqtt_port
        daemon_cfg["mqtt"]["cache_path"] = str(cache_path)
        daemon_cfg["camera"]["sim_socket_path"] = str(cam_sock)
        daemon_cfg["vision"]["gatekeeper_threshold"] = 0.05
        cfg_path.write_text(json.dumps(daemon_cfg, indent=2), encoding="utf-8")

        proc = subprocess.Popen(
            [str(DAEMON_BIN), str(cfg_path), "--no-console"],
            cwd=str(CAPSTONE_ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )
        try:
            deadline = time.monotonic() + 15.0
            booted = False
            while time.monotonic() < deadline:
                recs = repo.recent_daemon_telemetry("SS-BOT-01", 20)
                if any(r["payload"].get("state") == "Idle" for r in recs) and pico.state == "READY_HOMED":
                    booted = True
                    break
                time.sleep(0.1)
            self.assertTrue(booted, f"Daemon did not reach Idle/READY_HOMED (pico={pico.state})")

            cmd_id = gw.publish_command("SS-BOT-01", "START_CYCLE", start_sector=0)
            deadline = time.monotonic() + 40.0
            saw_acked = False
            saw_clean_result = False
            while time.monotonic() < deadline:
                lc = repo.get_command_lifecycle(cmd_id, stale_after_ms=10000)
                if lc and lc["state"] in ("DAEMON_ACKED", "OUTPUTS_OFF"):
                    saw_acked = True
                recs = repo.recent_daemon_telemetry("SS-BOT-01", 40)
                if any(r["topic"].endswith("telemetry/clean_result") for r in recs):
                    saw_clean_result = True
                if saw_acked and saw_clean_result:
                    break
                time.sleep(0.1)
            self.assertTrue(saw_acked, "START_CYCLE was not acknowledged by C++ daemon")
            self.assertTrue(saw_clean_result, "Expected telemetry/clean_result from C++ daemon")

            halt_id = gw.publish_command("SS-BOT-01", "EMERGENCY_HALT", reason="test_halt")
            deadline = time.monotonic() + 5.0
            outputs_off = False
            while time.monotonic() < deadline:
                lc = repo.get_command_lifecycle(halt_id, stale_after_ms=5000)
                if lc and lc["acked_at_ns"] is not None:
                    with plant_lock:
                        outputs_off = pty_bridge.stop_observation(lc["requested_at_ns"], time.monotonic_ns()) is not None
                    if outputs_off:
                        break
                time.sleep(0.05)
            self.assertTrue(outputs_off, f"EMERGENCY_HALT did not confirm OUTPUTS_OFF (pico={pico.state})")

            deadline = time.monotonic() + 3.0
            while time.monotonic() < deadline and abs(phys.v_mm_s) > 0.5:
                time.sleep(0.02)
            self.assertLessEqual(abs(phys.v_mm_s), 0.5, "Plant did not settle after output inhibition")

            gw.publish_command("SS-BOT-01", "CLEAR_FAULT", reason="test_clear")
            deadline = time.monotonic() + 160.0
            re_homed = False
            while time.monotonic() < deadline:
                if pico.state == "READY_HOMED" and pico.reference_valid:
                    re_homed = True
                    break
                time.sleep(0.1)
            self.assertTrue(re_homed, f"CLEAR_FAULT did not re-home Pico (pico={pico.state})")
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
            gw.stop()
            broker.stop()
            for p in (cfg_path, cache_path, pty_link, cam_sock):
                if p.exists() or p.is_symlink():
                    p.unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
