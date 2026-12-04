"""Scenario parity verification running real C++ solar_edge_daemon against PicoFirmwareSIL + SIM2."""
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
class TestCppScenarioParity(unittest.TestCase):
    def _launch_cpp_harness(
        self,
        *,
        env: SolarPanelEnvironment,
        phys: GantryPhysics3D,
        hw: HardwarePlant,
        pico: PicoFirmwareSIL,
        tag: str,
        total_sectors: int = 1,
        gatekeeper_threshold: float = 0.10,
        require_stage2: bool = True,
    ):
        cam = SyntheticOverheadCamera(load_baseline_config(), seed=42)
        broker = ManagedMqttBroker()
        port = broker.start()
        repo = TelemetryRepository(":memory:")
        gw = MqttGateway(repo, broker_host="127.0.0.1", broker_port=port)
        gw.start()

        pid = os.getpid()
        pty_link = Path(tempfile.gettempdir()) / f"parity_pty_{tag}_{pid}"
        cam_sock = Path(tempfile.gettempdir()) / f"parity_cam_{tag}_{pid}.sock"
        cache_path = Path(tempfile.gettempdir()) / f"parity_cache_{tag}_{pid}.json"
        cfg_path = Path(tempfile.gettempdir()) / f"parity_cfg_{tag}_{pid}.json"

        plant_lock = threading.Lock()
        pty_bridge = SimPicoPtyBridge(pico, symlink_path=pty_link, lock=plant_lock)
        pty_bridge.start()
        cam_srv = SimCameraSocketServer(cam_sock, cam, env, phys, fps=10.0)
        cam_srv.start()

        daemon_cfg = json.loads((SIM_ROOT / "config" / "daemon.sim.ec01.json").read_text(encoding="utf-8"))
        daemon_cfg["system"].update(total_sectors=total_sectors, operation_mode="sector_stepped", time_scale=1.0)
        daemon_cfg["serial"]["device_path"] = str(pty_link)
        daemon_cfg["mqtt"]["broker_port"] = port
        daemon_cfg["mqtt"]["cache_path"] = str(cache_path)
        daemon_cfg["camera"]["sim_socket_path"] = str(cam_sock)
        daemon_cfg["vision"]["gatekeeper_threshold"] = gatekeeper_threshold
        daemon_cfg["vision"]["require_stage2_detections"] = require_stage2
        cfg_path.write_text(json.dumps(daemon_cfg, indent=2), encoding="utf-8")

        proc = subprocess.Popen(
            [str(DAEMON_BIN), str(cfg_path), "--no-console"],
            cwd=str(CAPSTONE_ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
        )

        def cleanup() -> None:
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

        deadline = time.monotonic() + 15.0
        booted = False
        while time.monotonic() < deadline:
            recs = repo.recent_daemon_telemetry("SS-BOT-01", 20)
            if any(r["payload"].get("state") == "Idle" for r in recs) and pico.state == "READY_HOMED":
                booted = True
                break
            time.sleep(0.1)
        if not booted:
            cleanup()
            self.fail(f"{tag}: C++ daemon did not reach Idle/READY_HOMED (pico={pico.state})")

        return repo, gw, (pty_bridge, plant_lock), cleanup

    def test_scn_a01_nominal_clean_abstains(self) -> None:
        cfg = load_baseline_config()
        env = SolarPanelEnvironment(cfg, seed=1)
        phys = GantryPhysics3D(cfg)
        phys.x_mm = phys.left_x_mm = phys.right_x_mm = 5.0
        hw = HardwarePlant(cfg, seed=1)
        pico = PicoFirmwareSIL(cfg, phys, hw, env)
        repo, gw, _, cleanup = self._launch_cpp_harness(
            env=env, phys=phys, hw=hw, pico=pico, tag="a01", gatekeeper_threshold=0.80
        )
        try:
            gw.publish_command("SS-BOT-01", "START_CYCLE", start_sector=0)
            deadline = time.monotonic() + 12.0
            res = None
            while time.monotonic() < deadline:
                for r in repo.recent_daemon_telemetry("SS-BOT-01", 40):
                    if r["topic"].endswith("telemetry/clean_result"):
                        res = r["payload"]
                        break
                if res is not None:
                    break
                time.sleep(0.1)
            self.assertIsNotNone(res)
            self.assertFalse(res.get("debris_detected", True))
            self.assertAlmostEqual(env.metrics()["water_delivered_mL"], 0.0, places=3)
        finally:
            cleanup()

    def test_scn_a03_heavy_dust_triggers_clean(self) -> None:
        cfg = load_baseline_config()
        env = SolarPanelEnvironment(cfg, seed=3)
        env.reset(uniform_dust=0.75, patches=[PatchSpec(x_mm=520.0, y_mm=0.0, radius_mm=50.0, stubborn=0.90)])
        phys = GantryPhysics3D(cfg)
        phys.x_mm = phys.left_x_mm = phys.right_x_mm = 5.0
        hw = HardwarePlant(cfg, seed=3)
        pico = PicoFirmwareSIL(cfg, phys, hw, env)
        repo, gw, _, cleanup = self._launch_cpp_harness(
            env=env, phys=phys, hw=hw, pico=pico, tag="a03", gatekeeper_threshold=0.05
        )
        try:
            gw.publish_command("SS-BOT-01", "START_CYCLE", start_sector=0)
            deadline = time.monotonic() + 45.0
            res = None
            while time.monotonic() < deadline:
                for r in repo.recent_daemon_telemetry("SS-BOT-01", 40):
                    if r["topic"].endswith("telemetry/clean_result"):
                        res = r["payload"]
                        break
                if res is not None:
                    break
                time.sleep(0.1)
            self.assertIsNotNone(res)
            self.assertTrue(res.get("debris_detected", False))
        finally:
            cleanup()

    def test_scn_c01_obstruction_and_d02_leak_fault_daemon(self) -> None:
        cfg = load_baseline_config()
        env = SolarPanelEnvironment(cfg, seed=4)
        env.reset(uniform_dust=0.75, patches=[PatchSpec(x_mm=520.0, y_mm=0.0, radius_mm=50.0, stubborn=0.90)])
        phys = GantryPhysics3D(cfg)
        phys.x_mm = phys.left_x_mm = phys.right_x_mm = 5.0
        phys.faults.obstacle_x_mm = 50.0
        hw = HardwarePlant(cfg, seed=4)
        pico = PicoFirmwareSIL(cfg, phys, hw, env)
        repo, gw, _, cleanup = self._launch_cpp_harness(
            env=env, phys=phys, hw=hw, pico=pico, tag="c01", gatekeeper_threshold=0.01, require_stage2=False
        )
        try:
            gw.publish_command("SS-BOT-01", "START_CYCLE", start_sector=0)
            deadline = time.monotonic() + 25.0
            faulted = False
            while time.monotonic() < deadline:
                if pico.state == "FAULT" and any(
                    r["payload"].get("state") == "Error" for r in repo.recent_daemon_telemetry("SS-BOT-01", 30)
                ):
                    faulted = True
                    break
                time.sleep(0.1)
            self.assertTrue(faulted, f"SCN-C01 did not transition Pico/Daemon to FAULT/Error (pico={pico.state})")
        finally:
            cleanup()

        env2 = SolarPanelEnvironment(cfg, seed=5)
        phys2 = GantryPhysics3D(cfg)
        phys2.x_mm = phys2.left_x_mm = phys2.right_x_mm = 5.0
        hw2 = HardwarePlant(cfg, seed=5)
        pico2 = PicoFirmwareSIL(cfg, phys2, hw2, env2)
        repo2, _, _, cleanup2 = self._launch_cpp_harness(env=env2, phys=phys2, hw=hw2, pico=pico2, tag="d02")
        try:
            hw2.faults.leak_detected = True
            deadline = time.monotonic() + 5.0
            faulted2 = False
            while time.monotonic() < deadline:
                if pico2.state == "FAULT" and any(
                    r["payload"].get("state") == "Error" for r in repo2.recent_daemon_telemetry("SS-BOT-01", 30)
                ):
                    faulted2 = True
                    break
                time.sleep(0.1)
            self.assertTrue(faulted2, f"SCN-D02 leak did not fault Pico/Daemon (pico={pico2.state})")
        finally:
            cleanup2()

    def test_scn_f02_remote_estop_disarms_and_settles(self) -> None:
        cfg = load_baseline_config()
        env = SolarPanelEnvironment(cfg, seed=6)
        env.reset(uniform_dust=0.50)
        phys = GantryPhysics3D(cfg)
        phys.x_mm = phys.left_x_mm = phys.right_x_mm = 5.0
        hw = HardwarePlant(cfg, seed=6)
        pico = PicoFirmwareSIL(cfg, phys, hw, env)
        repo, gw, (pty_bridge, plant_lock), cleanup = self._launch_cpp_harness(
            env=env, phys=phys, hw=hw, pico=pico, tag="f02", gatekeeper_threshold=0.01, require_stage2=False
        )
        try:
            gw.publish_command("SS-BOT-01", "START_CYCLE", start_sector=0)
            time.sleep(0.5)
            halt_id = gw.publish_command("SS-BOT-01", "EMERGENCY_HALT", reason="scn_f02")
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
            self.assertTrue(outputs_off, f"SCN-F02 did not confirm OUTPUTS_OFF (pico={pico.state})")
        finally:
            cleanup()


if __name__ == "__main__":
    unittest.main()
