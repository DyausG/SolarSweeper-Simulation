"""Benchmark closed-loop C++ solar_edge_daemon + PTY/COBS RTT + E-stop-to-OUTPUTS_OFF + VmHWM."""
from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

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


def _read_proc_vmhwm_kb(pid: int) -> int:
    try:
        for line in Path(f"/proc/{pid}/status").read_text(encoding="utf-8").splitlines():
            if line.startswith("VmHWM:"):
                return int(line.split()[1])
    except Exception:
        pass
    return 0


def _pct(vals: list[float], p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = (p / 100.0) * (len(s) - 1)
    lo = int(idx)
    hi = min(lo + 1, len(s) - 1)
    frac = idx - lo
    return s[lo] * (1.0 - frac) + s[hi] * frac


def main() -> int:
    parser = argparse.ArgumentParser(description="Benchmark C++ daemon closed-loop simulation")
    parser.add_argument("--cycles", type=int, default=20)
    args = parser.parse_args()

    if not DAEMON_BIN.is_file():
        print(f"ERROR: solar_edge_daemon not found at {DAEMON_BIN}", file=sys.stderr)
        return 1

    cfg = load_baseline_config()
    env = SolarPanelEnvironment(cfg, seed=1)
    phys = GantryPhysics3D(cfg)
    phys.x_mm = phys.left_x_mm = phys.right_x_mm = 5.0
    hw = HardwarePlant(cfg, seed=1)
    pico = PicoFirmwareSIL(cfg, phys, hw, env)
    cam = SyntheticOverheadCamera(cfg, seed=1)

    broker = ManagedMqttBroker()
    mqtt_port = broker.start()
    repo = TelemetryRepository(":memory:")
    gw = MqttGateway(repo, broker_host="127.0.0.1", broker_port=mqtt_port)
    gw.start()

    pid = os.getpid()
    pty_link = Path(tempfile.gettempdir()) / f"bench_pty_{pid}"
    cam_sock = Path(tempfile.gettempdir()) / f"bench_cam_{pid}.sock"
    cache_path = Path(tempfile.gettempdir()) / f"bench_cache_{pid}.json"
    cfg_path = Path(tempfile.gettempdir()) / f"bench_cfg_{pid}.json"

    pty_bridge = SimPicoPtyBridge(pico, symlink_path=pty_link)
    pty_bridge.start()
    cam_srv = SimCameraSocketServer(cam_sock, cam, env, phys, fps=20.0)
    cam_srv.start()

    daemon_cfg = json.loads((SIM_ROOT / "config" / "daemon.sim.ec01.json").read_text(encoding="utf-8"))
    daemon_cfg["system"]["total_sectors"] = 1
    daemon_cfg["serial"]["device_path"] = str(pty_link)
    daemon_cfg["mqtt"]["broker_port"] = mqtt_port
    daemon_cfg["mqtt"]["cache_path"] = str(cache_path)
    daemon_cfg["camera"]["sim_socket_path"] = str(cam_sock)
    daemon_cfg["vision"]["gatekeeper_threshold"] = 0.90
    cfg_path.write_text(json.dumps(daemon_cfg, indent=2), encoding="utf-8")

    proc = subprocess.Popen(
        [str(DAEMON_BIN), str(cfg_path), "--no-console"],
        cwd=str(CAPSTONE_ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    cycle_lat_ms: list[float] = []
    estop_ms = 0.0
    vm_hwm_kb = 0
    try:
        deadline = time.monotonic() + 12.0
        while time.monotonic() < deadline:
            recs = repo.recent_daemon_telemetry("SS-BOT-01", 20)
            if any(r["payload"].get("state") == "Idle" for r in recs) and pico.state == "READY_HOMED":
                break
            time.sleep(0.05)

        for _ in range(args.cycles):
            prev_count = len(repo.recent_daemon_telemetry("SS-BOT-01", 200))
            t0 = time.perf_counter()
            gw.publish_command("SS-BOT-01", "START_CYCLE", start_sector=0)
            c_deadline = time.monotonic() + 10.0
            while time.monotonic() < c_deadline:
                recs = repo.recent_daemon_telemetry("SS-BOT-01", 200)
                if len(recs) > prev_count and any(
                    r["topic"].endswith("telemetry/clean_result") for r in recs[prev_count:]
                ):
                    cycle_lat_ms.append((time.perf_counter() - t0) * 1000.0)
                    break
                time.sleep(0.01)
            time.sleep(0.05)

        vm_hwm_kb = _read_proc_vmhwm_kb(proc.pid)
        t_estop = time.perf_counter()
        gw.publish_command("SS-BOT-01", "EMERGENCY_HALT", reason="bench")
        e_deadline = time.monotonic() + 5.0
        while time.monotonic() < e_deadline:
            if pico.state in ("DISARMED", "FAULT"):
                estop_ms = (time.perf_counter() - t_estop) * 1000.0
                break
            time.sleep(0.005)
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3.0)
        except subprocess.TimeoutExpired:
            proc.kill()
        cam_srv.stop()
        pty_bridge.stop()
        gw.stop()
        broker.stop()
        for p in (cfg_path, cache_path, pty_link, cam_sock):
            if p.exists() or p.is_symlink():
                p.unlink(missing_ok=True)

    report = {
        "cycles_completed": len(cycle_lat_ms),
        "cycle_latency_ms": {
            "mean": round(statistics.mean(cycle_lat_ms), 2) if cycle_lat_ms else 0.0,
            "p50": round(_pct(cycle_lat_ms, 50), 2),
            "p95": round(_pct(cycle_lat_ms, 95), 2),
            "p99": round(_pct(cycle_lat_ms, 99), 2),
        },
        "estop_to_outputs_off_ms": round(estop_ms, 2),
        "daemon_vm_hwm_kb": vm_hwm_kb,
        "pty_frames_rx": pty_bridge.frames_rx,
        "pty_frames_tx": pty_bridge.frames_tx,
        "mqtt_backend": broker.backend_kind,
    }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
