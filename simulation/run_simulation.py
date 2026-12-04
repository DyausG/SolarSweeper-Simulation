"""SolarSweeper Digital Twin & Software-in-the-Loop (SIL) Simulation CLI Runner.

Supports CAD asset export, headless single/full-suite scenario verification with
JSON/Markdown report generation, scenario listing, and launching the live WebGL
Digital Twin & Fleet Management server.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from simulation.cad_assets.export_cad import export_all
from simulation.sim.config import SIM_ROOT, load_baseline_config
from simulation.sim.scenarios import SCENARIO_CATALOGUE, ScenarioRunResult, run_scenario_headless


REPORTS_DIR = SIM_ROOT / "reports"


def _format_markdown_report(
    results: list[ScenarioRunResult],
    total_wall_s: float,
    cfg_source: str,
) -> str:
    passed = sum(1 for r in results if r.passed)
    failed = len(results) - passed

    lines: list[str] = [
        "# SolarSweeper Digital Twin & SIL Verification Report",
        "",
        f"- **Baseline Source:** `{cfg_source}` (HW-V1-A / EC01)",
        f"- **Total Scenarios:** {len(results)}",
        f"- **Passed:** {passed}",
        f"- **Failed:** {failed}",
        f"- **Total Wall Time:** {total_wall_s:.2f} s",
        "",
        "> [!NOTE]",
        "> Empirical cleaning rates, adhesion coefficients, and visual noise terms in this simulation are parameterized assumptions grounded against the HW-V1-A / EC01 architectural baseline and require physical hardware validation.",
        "",
        "## Scenario Matrix (Groups A–F)",
        "",
        "| ID | Group | Name | Status | Final FSM | Pico State | Boot ID | Cleanliness (%) | Overall Removed (%) | Water (mL) | PR (Est.) | Latched Faults | Notes |",
        "|---|---|---|---|---|---|---:|---:|---:|---:|---:|---|---|",
    ]

    for r in results:
        status = "PASS" if r.passed else "FAIL"
        env = r.env_metrics
        pr_str = f"{env['performance_ratio']:.4f}"
        faults_str = ", ".join(r.latched_faults) if r.latched_faults else "none"
        notes = "; ".join(r.reasons) if r.reasons else "All checks satisfied"
        lines.append(
            f"| {r.scenario_id} | {r.group} | {r.name} | **{status}** | "
            f"`{r.final_fsm_state}` | `{r.final_pico_state}` | {r.boot_id} | "
            f"{env['cleanliness_pct']:.1f} | {env['overall_removed_pct']:.1f} | "
            f"{env['water_delivered_mL']:.1f} | {pr_str} | {faults_str} | {notes} |"
        )

    lines.extend([
        "",
        "## Subsystem Verification Details",
        "",
    ])
    for r in results:
        lines.append(f"### {r.scenario_id}: {r.name} ({'PASS' if r.passed else 'FAIL'})")
        lines.append("")
        lines.append(f"- **Group:** {r.group}")
        lines.append(
            f"- **Runtime:** {r.sim_duration_s:.2f} s simulated in {r.wall_duration_s:.3f} s wall time"
        )
        lines.append(
            f"- **Terminal States:** Edge FSM=`{r.final_fsm_state}`, Pico=`{r.final_pico_state}`, `boot_id={r.boot_id}`"
        )
        dm = r.daemon_metrics
        lines.append(
            f"- **Telemetry & Comms:** Commands={dm.get('command_count', 0)}, Telemetry={dm.get('telemetry_count', 0)}, "
            f"Retries={dm.get('serial_retries', 0)}, CorruptedTX={dm.get('corrupted_tx', 0)}, "
            f"MQTTDelivered={r.extra.get('mqtt_delivered_count', 0)}, "
            f"Cached={dm.get('cached_telemetry_count', 0)}, Replayed={dm.get('replayed_telemetry_count', 0)}, "
            f"SchemaErrors={dm.get('schema_validation_errors', 0)}"
        )
        bv = r.hw_snapshot.get("battery_protected_mV", 0) / 1000.0
        lines.append(
            f"- **Hardware Snapshot:** VBATT_PROT={bv:.2f} V, "
            f"Reservoir={r.hw_snapshot.get('reservoir_mL', 0):.1f} mL, "
            f"WaterOK={r.hw_snapshot.get('water_ok')}, ChainOK={r.hw_snapshot.get('chain_ok')}"
        )
        lines.append(
            f"- **Physics Snapshot:** X={r.phys_snapshot.get('x_mm', 0):.2f} mm, "
            f"YawSkew={r.phys_snapshot.get('yaw_skew_deg', 0):.3f} deg, "
            f"Contact={r.phys_snapshot.get('normal_contact_N', 0):.2f} N, "
            f"RollerRPM={r.phys_snapshot.get('roller_rpm', 0):.1f}"
        )
        if r.vision_report:
            lines.append(
                f"- **Vision Report:** WetMask=`{r.vision_report.get('wet_zone_mask')}`, "
                f"EstDust=`{r.vision_report.get('estimated_dust_level')}`, "
                f"Action=`{r.vision_report.get('recommended_action')}`, "
                f"Abstain=`{r.vision_report.get('abstain')}`"
            )
        lines.append(f"- **Assertions:** {', '.join(r.reasons) if r.reasons else 'All checks satisfied'}")
        lines.append("")

    return "\n".join(lines)


def run_all_scenarios() -> int:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    cfg = load_baseline_config()
    ordered_ids = sorted(SCENARIO_CATALOGUE.keys())

    results: list[ScenarioRunResult] = []
    t0 = time.perf_counter()
    for sid in ordered_ids:
        spec = SCENARIO_CATALOGUE[sid]
        res = run_scenario_headless(spec, cfg=cfg)
        results.append(res)
        tag = "PASS" if res.passed else "FAIL"
        print(
            f"[{tag}] {res.scenario_id:<8} | {res.name:<38} | "
            f"FSM={res.final_fsm_state:<14} | Clean={res.env_metrics['cleanliness_pct']:5.1f}% | "
            f"Water={res.env_metrics['water_delivered_mL']:5.1f} mL"
        )
    total_wall = time.perf_counter() - t0

    passed = sum(1 for r in results if r.passed)
    failed = len(results) - passed

    json_payload: dict[str, Any] = {
        "baseline": cfg.revision,
        "total_scenarios": len(results),
        "passed": passed,
        "failed": failed,
        "total_wall_duration_s": round(total_wall, 3),
        "scenarios": [r.to_dict() for r in results],
    }
    json_path = REPORTS_DIR / "simulation_verification_report.json"
    md_path = REPORTS_DIR / "simulation_verification_report.md"

    json_path.write_text(json.dumps(json_payload, indent=2), encoding="utf-8")
    md_path.write_text(_format_markdown_report(results, total_wall, cfg.revision), encoding="utf-8")

    print("-" * 92)
    print(f"Summary: {passed}/{len(results)} passed ({failed} failed) in {total_wall:.2f} s")
    print(f"Reports written to:\n  - {json_path}\n  - {md_path}")
    return 0 if failed == 0 else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="SolarSweeper Digital Twin & Software-in-the-Loop (SIL) Runner"
    )
    parser.add_argument("--export-cad", action="store_true", help="Export STL/OBJ, URDF, MJCF, and Webots assets")
    parser.add_argument("--list-scenarios", action="store_true", help="List all registered scenarios")
    parser.add_argument("--scenario", type=str, help="Run a single scenario headless by ID (e.g. SCN-A03)")
    parser.add_argument("--run-all-scenarios", action="store_true", help="Run all 21 scenarios and emit verification reports")
    parser.add_argument("--serve", action="store_true", help="Start the live Digital Twin WebGL & MQTT/REST backend")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="HTTP bind host for --serve")
    parser.add_argument("--port", type=int, default=8080, help="HTTP bind port for --serve")
    parser.add_argument(
        "--daemon-mode",
        choices=["python", "cpp"],
        default="python",
        help="Edge daemon backend when --serve is active",
    )
    parser.add_argument(
        "--camera-backend",
        choices=["auto", "mujoco", "synth"],
        default="auto",
        help="Camera renderer backend when --daemon-mode cpp is active (auto tries mujoco, falls back to synth)",
    )
    parser.add_argument(
        "--gatekeeper-threshold",
        type=float,
        default=0.05,
        help="Stage-1 gatekeeper threshold when --daemon-mode cpp is active",
    )
    parser.add_argument(
        "--no-gatekeeper",
        action="store_true",
        help="Disable Stage-1 gatekeeper when --daemon-mode cpp is active",
    )

    args = parser.parse_args(argv)

    if args.export_cad:
        stats = export_all()
        print(json.dumps(stats, indent=2))
        return 0

    if args.list_scenarios:
        for sid in sorted(SCENARIO_CATALOGUE.keys()):
            spec = SCENARIO_CATALOGUE[sid]
            print(f"{spec.scenario_id} [{spec.group}] {spec.name}: {spec.description}")
        return 0

    if args.run_all_scenarios:
        return run_all_scenarios()

    if args.scenario:
        sid = args.scenario.strip().upper()
        if sid not in SCENARIO_CATALOGUE:
            print(f"Unknown scenario '{sid}'. Valid IDs: {', '.join(sorted(SCENARIO_CATALOGUE.keys()))}", file=sys.stderr)
            return 2
        res = run_scenario_headless(SCENARIO_CATALOGUE[sid])
        print(json.dumps(res.to_dict(), indent=2))
        return 0 if res.passed else 1

    if args.serve:
        from simulation.cloud.broker_backend import create_server

        sid = (args.scenario or "SCN-A03").strip().upper()
        server, orch = create_server(
            host=args.host,
            port=args.port,
            initial_scenario=sid,
            external_daemon=(args.daemon_mode == "cpp"),
        )
        cpp_resources: dict[str, Any] = {}
        if args.daemon_mode == "cpp":
            import os
            import subprocess
            import tempfile
            from simulation.cloud.mqtt_gateway import MqttGateway
            from simulation.cloud.mqtt_test_broker import ManagedMqttBroker
            from simulation.edge.sim_camera_server import SimCameraSocketServer
            from simulation.edge.sim_pico_pty import SimPicoPtyBridge

            broker = ManagedMqttBroker()
            mqtt_port = broker.start()
            gw = MqttGateway(orch.repo, broker_host="127.0.0.1", broker_port=mqtt_port)
            gw.start()
            orch.mqtt_gateway = gw  # type: ignore[attr-defined]

            pty_link = Path("/tmp/solar_pico_pty")
            cam_sock = Path("/tmp/solar_sim_cam.sock")
            if args.camera_backend in ("auto", "mujoco"):
                try:
                    from simulation.edge.camera_mujoco import AsyncMujocoCameraProxy

                    orch.daemon.camera = AsyncMujocoCameraProxy(orch.cfg)  # type: ignore[assignment]
                    print("[INFO] Camera backend: MuJoCo 3D offscreen renderer (process-isolated overhead_camera)")
                except Exception as exc:
                    if args.camera_backend == "mujoco":
                        raise
                    print(f"[WARN] MuJoCo unavailable ({exc}); falling back to SyntheticOverheadCamera")
            cam_srv = SimCameraSocketServer(cam_sock, orch.daemon.camera, orch.env, orch.phys, fps=5.0, lock=orch._lock)
            cam_srv.start()
            # Wait for camera renderer warm-up (MuJoCo GLFW/OpenGL init) before starting Pico PTY lease loop
            warm_deadline = time.monotonic() + 5.0
            while cam_srv.latest_rgb is None and time.monotonic() < warm_deadline:
                time.sleep(0.05)
            pty_bridge = SimPicoPtyBridge(orch.pico, symlink_path=pty_link, lock=orch._lock)
            pty_bridge.start()
            orch._pty_bridge = pty_bridge  # type: ignore[attr-defined]
            orch._cam_srv = cam_srv  # type: ignore[attr-defined]

            base_cfg = json.loads((SIM_ROOT / "config" / "daemon.sim.ec01.json").read_text(encoding="utf-8"))
            base_cfg["mqtt"]["broker_port"] = mqtt_port
            base_cfg["vision"]["enable_gatekeeper"] = not args.no_gatekeeper
            base_cfg["vision"]["gatekeeper_threshold"] = float(args.gatekeeper_threshold)
            tmp_cfg = Path(tempfile.gettempdir()) / f"daemon_sim_ec01_{os.getpid()}.json"
            tmp_cfg.write_text(json.dumps(base_cfg, indent=2), encoding="utf-8")

            capstone_root = Path(os.environ.get("CAPSTONE_ROOT", "/home/ritwikg/Repository/capstone"))
            daemon_bin = capstone_root / "build" / "solar_edge_daemon"
            daemon_proc = subprocess.Popen(
                [str(daemon_bin), str(tmp_cfg), "--no-console"],
                cwd=str(capstone_root),
            )
            cpp_resources = {
                "broker": broker,
                "gw": gw,
                "pty_bridge": pty_bridge,
                "cam_srv": cam_srv,
                "daemon_proc": daemon_proc,
                "tmp_cfg": tmp_cfg,
            }
            print(f"C++ solar_edge_daemon attached (MQTT={broker.backend_kind}:{mqtt_port}, PTY={pty_link})")

        url = f"http://{args.host}:{args.port}/"
        print(f"SolarSweeper Digital Twin serving at {url} (initial scenario: {sid}, daemon={args.daemon_mode})")
        print("Press Ctrl+C to stop.")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nShutting down Digital Twin server...")
        finally:
            if cpp_resources:
                dp = cpp_resources["daemon_proc"]
                dp.terminate()
                try:
                    dp.wait(timeout=3.0)
                except Exception:
                    dp.kill()
                cpp_resources["cam_srv"].stop()
                cpp_resources["pty_bridge"].stop()
                cpp_resources["gw"].stop()
                cpp_resources["broker"].stop()
                cpp_resources["tmp_cfg"].unlink(missing_ok=True)
            orch.stop_background_loop()
            server.shutdown()
            server.server_close()
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
