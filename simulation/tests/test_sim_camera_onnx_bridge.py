"""Tests SyntheticOverheadCamera (640x368) -> SIM2 socket -> C++ solar_edge_daemon ONNX cascade."""
from __future__ import annotations

import json
import os
import subprocess
import tempfile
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
class TestSimCameraOnnxBridge(unittest.TestCase):
    def _run_daemon_case(
        self,
        *,
        env: SolarPanelEnvironment,
        phys: GantryPhysics3D,
        gatekeeper_threshold: float,
        require_stage2: bool,
        confidence_threshold: float = 0.20,
        tag: str,
    ) -> tuple[list[dict], int]:
        cfg = load_baseline_config()
        hw = HardwarePlant(cfg, seed=11)
        pico = PicoFirmwareSIL(cfg, phys, hw, env)
        cam = SyntheticOverheadCamera(cfg, seed=11)

        broker = ManagedMqttBroker()
        mqtt_port = broker.start()
        repo = TelemetryRepository(":memory:")
        gw = MqttGateway(repo, broker_host="127.0.0.1", broker_port=mqtt_port)
        gw.start()

        pid = os.getpid()
        pty_link = Path(tempfile.gettempdir()) / f"test_cam_pty_{tag}_{pid}"
        cam_sock = Path(tempfile.gettempdir()) / f"test_cam_sim2_{tag}_{pid}.sock"
        cache_path = Path(tempfile.gettempdir()) / f"test_cam_cache_{tag}_{pid}.json"
        cfg_path = Path(tempfile.gettempdir()) / f"test_cam_cfg_{tag}_{pid}.json"

        pty_bridge = SimPicoPtyBridge(pico, symlink_path=pty_link)
        pty_bridge.start()
        cam_srv = SimCameraSocketServer(cam_sock, cam, env, phys, fps=10.0)
        cam_srv.start()

        daemon_cfg = json.loads((SIM_ROOT / "config" / "daemon.sim.ec01.json").read_text(encoding="utf-8"))
        daemon_cfg["system"].update(total_sectors=1, operation_mode="sector_stepped", time_scale=1.0)
        daemon_cfg["serial"]["device_path"] = str(pty_link)
        daemon_cfg["mqtt"]["broker_port"] = mqtt_port
        daemon_cfg["mqtt"]["cache_path"] = str(cache_path)
        daemon_cfg["camera"]["sim_socket_path"] = str(cam_sock)
        daemon_cfg["vision"]["gatekeeper_threshold"] = gatekeeper_threshold
        daemon_cfg["vision"]["require_stage2_detections"] = require_stage2
        daemon_cfg["vision"]["confidence_threshold"] = confidence_threshold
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
                recs = repo.recent_daemon_telemetry("SS-BOT-01", 20)
                if any(r["payload"].get("state") == "Idle" for r in recs) and pico.state == "READY_HOMED":
                    break
                time.sleep(0.1)

            gw.publish_command("SS-BOT-01", "START_CYCLE", start_sector=0)
            deadline = time.monotonic() + 45.0
            while time.monotonic() < deadline:
                recs = repo.recent_daemon_telemetry("SS-BOT-01", 40)
                if any(r["topic"].endswith("telemetry/clean_result") for r in recs):
                    break
                time.sleep(0.1)

            return repo.recent_daemon_telemetry("SS-BOT-01", 60), cam_srv.frame_id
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

    def test_clean_dirty_and_occluded_synthetic_frames_over_sim2(self) -> None:
        cfg = load_baseline_config()

        # 1. Clean panel -> EvSectorClear
        env_clean = SolarPanelEnvironment(cfg, seed=11)
        phys_clean = GantryPhysics3D(cfg)
        phys_clean.x_mm = phys_clean.left_x_mm = phys_clean.right_x_mm = 5.0
        recs_clean, frames_clean = self._run_daemon_case(
            env=env_clean,
            phys=phys_clean,
            gatekeeper_threshold=0.80,
            require_stage2=True,
            tag="clean",
        )
        clean_res = [r["payload"] for r in recs_clean if r["topic"].endswith("telemetry/clean_result")]
        self.assertTrue(clean_res, "Did not receive clean_result for clean synthetic panel")
        self.assertFalse(clean_res[-1].get("debris_detected", True))
        self.assertGreater(frames_clean, 0)

        # 2. Dirty Zone B panel -> Stage-1/Stage-2 triggers cleaning
        env_dirty = SolarPanelEnvironment(cfg, seed=12)
        env_dirty.reset(
            uniform_dust=0.60,
            patches=[PatchSpec(x_mm=600.0, y_mm=0.0, radius_mm=100.0, stubborn=0.9)],
        )
        phys_dirty = GantryPhysics3D(cfg)
        phys_dirty.x_mm = phys_dirty.left_x_mm = phys_dirty.right_x_mm = 5.0
        recs_dirty, frames_dirty = self._run_daemon_case(
            env=env_dirty,
            phys=phys_dirty,
            gatekeeper_threshold=0.01,
            require_stage2=False,
            confidence_threshold=0.10,
            tag="dirty",
        )
        dirty_res = [r["payload"] for r in recs_dirty if r["topic"].endswith("telemetry/clean_result")]
        self.assertTrue(dirty_res, "Did not receive clean_result for dirty synthetic panel")
        self.assertTrue(dirty_res[-1].get("debris_detected", False))
        self.assertGreater(frames_dirty, 0)

        # 3. SCN-B03 occlusion abstention
        env_occ = SolarPanelEnvironment(cfg, seed=13)
        env_occ.reset(
            uniform_dust=0.0,
            patches=[PatchSpec(x_mm=250.0, y_mm=0.0, radius_mm=30.0, stubborn=0.9)],
        )
        phys_occ = GantryPhysics3D(cfg)
        phys_occ.x_mm = phys_occ.left_x_mm = phys_occ.right_x_mm = 5.0
        recs_occ, _ = self._run_daemon_case(
            env=env_occ,
            phys=phys_occ,
            gatekeeper_threshold=0.80,
            require_stage2=True,
            tag="occ",
        )
        occ_res = [r["payload"] for r in recs_occ if r["topic"].endswith("telemetry/clean_result")]
        self.assertTrue(occ_res, "Did not receive clean_result for SCN-B03 occlusion test")
        self.assertFalse(occ_res[-1].get("debris_detected", True))


if __name__ == "__main__":
    unittest.main()
