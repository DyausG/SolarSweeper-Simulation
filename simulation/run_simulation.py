"""SolarSweeper Digital Twin & Software-in-the-Loop (SIL) Simulation CLI Runner.

Supports CAD asset export, headless single/full-suite scenario verification with
JSON/Markdown report generation, scenario listing, and launching the live WebGL
Digital Twin & Fleet Management server.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from contextlib import ExitStack
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from simulation.cad_assets.export_cad import export_all
from simulation.sim.config import SIM_ROOT, load_baseline_config
from simulation.sim.scenarios import SCENARIO_CATALOGUE, ScenarioRunResult, run_scenario_headless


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


def run_all_scenarios(report_dir: Path = Path(".artifacts/scenarios")) -> int:
    report_dir.mkdir(parents=True, exist_ok=True)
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
    json_path = report_dir / "simulation_verification_report.json"
    md_path = report_dir / "simulation_verification_report.md"

    json_path.write_text(json.dumps(json_payload, indent=2), encoding="utf-8")
    md_path.write_text(_format_markdown_report(results, total_wall, cfg.revision), encoding="utf-8")

    print("-" * 92)
    print(f"Summary: {passed}/{len(results)} passed ({failed} failed) in {total_wall:.2f} s")
    print(f"Reports written to:\n  - {json_path}\n  - {md_path}")
    return 0 if failed == 0 else 1


def start_native_bridge(
    orch: Any,
    args: argparse.Namespace,
    daemon_bin: Path,
    resources: ExitStack,
    gateway: Any = None,
) -> Any:
    """Connect one daemon to its virtual controller, camera, and shared broker."""
    import subprocess
    import tempfile

    from simulation.cloud.mqtt_gateway import MqttGateway
    from simulation.cloud.mqtt_test_broker import ManagedMqttBroker
    from simulation.edge.sim_camera_server import SimCameraSocketServer
    from simulation.edge.sim_pico_pty import SimPicoPtyBridge

    # Use short, per-instance paths for AF_UNIX and never reuse a stale PTY.
    ipc = Path(resources.enter_context(tempfile.TemporaryDirectory(prefix=f"ss-{orch.machine_id}-", dir="/tmp")))
    mqtt_host, mqtt_port = args.mqtt_host, args.mqtt_port
    if gateway is None:
        if mqtt_host is None:
            broker = ManagedMqttBroker()
            resources.callback(broker.stop)
            mqtt_host, mqtt_port = "127.0.0.1", broker.start()
        gateway = MqttGateway(orch.repo, broker_host=mqtt_host, broker_port=mqtt_port)
        resources.callback(gateway.stop)
        gateway.start()
    orch.mqtt_gateway = gateway

    camera = orch.daemon.camera
    if args.camera_backend != "synth":
        try:
            from simulation.edge.camera_mujoco import AsyncMujocoCameraProxy
            camera = AsyncMujocoCameraProxy(orch.cfg)
            resources.callback(camera.close)
            print(f"[{orch.machine_label}] Camera backend: MuJoCo (offscreen)")
        except Exception as exc:
            if args.camera_backend == "mujoco":
                raise
            print(f"[{orch.machine_label}] MuJoCo unavailable ({exc}). Using the synthetic camera.")

    cam_sock, pty_link = ipc / "camera.sock", ipc / "pico"
    cam_srv = SimCameraSocketServer(cam_sock, camera, orch.env, orch.phys, fps=4.0, lock=orch._lock, pico=orch.pico)
    resources.callback(cam_srv.stop)
    cam_srv.start()
    warm_deadline = time.monotonic() + 5.0
    while cam_srv.latest_rgb is None and time.monotonic() < warm_deadline:
        time.sleep(0.05)
    if cam_srv.latest_rgb is None:
        raise RuntimeError(f"The native camera for {orch.machine_label} failed to publish its initial frame.")
    pty_bridge = SimPicoPtyBridge(orch.pico, symlink_path=pty_link, lock=orch._lock)
    resources.callback(pty_bridge.stop)
    pty_bridge.start()
    orch._pty_bridge = pty_bridge
    orch._cam_srv = cam_srv

    config = json.loads((SIM_ROOT / "config" / "daemon.sim.ec01.json").read_text(encoding="utf-8"))
    if args.native_operation_mode:
        config["system"]["operation_mode"] = args.native_operation_mode
        if args.native_operation_mode == "sector_stepped":
            config["system"]["time_scale"] = 1.0
    config["serial"]["device_path"] = str(pty_link)
    config["camera"]["sim_socket_path"] = str(cam_sock)
    config["mqtt"].update(
        broker_host=mqtt_host,
        broker_port=mqtt_port,
        client_id=orch.device_uid,
        topic_prefix=f"solarsweeper/{orch.device_uid}",
        cache_path=str(ipc / "telemetry.json"),
    )
    profile = {}
    if args.vision_profile:
        profile = json.loads(args.vision_profile.read_text(encoding="utf-8"))
    config["vision"]["enable_gatekeeper"] = not args.no_gatekeeper
    config["vision"]["gatekeeper_threshold"] = (
        args.gatekeeper_threshold if args.gatekeeper_threshold is not None else profile.get("threshold", 0.05)
    )
    config["vision"]["intra_op_threads"] = 1
    if orch.selected_panel_style.startswith("img:"):
        config["vision"]["gatekeeper_diagnostic_only"] = True
        config["vision"]["confidence_threshold"] = 0.10
        if orch.selected_panel_style in ("img:soiled", "img:bird_droppings"):
            config["vision"]["class_map"]["0"] = {"name": "bird_dropping", "action": "wet_clean"}
    else:
        config["vision"]["gatekeeper_diagnostic_only"] = profile.get("diagnostic_only", False)
    config_path = ipc / "daemon.json"
    config_path.write_text(json.dumps(config, indent=2), encoding="utf-8")

    process = subprocess.Popen([str(daemon_bin), str(config_path), "--no-console"], cwd=daemon_bin.parents[1])

    def stop_daemon() -> None:
        if process.poll() is not None:
            return
        process.terminate()
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()

    resources.callback(stop_daemon)
    orch._native_process = process
    orch.publish_maintenance_snapshot(force=True)
    print(f"[{orch.machine_label}/{orch.device_uid}] Native daemon attached (MQTT={mqtt_host}:{mqtt_port}, panel={orch.selected_panel_style})")
    return process


def start_native_bridges(
    machines: dict[str, Any],
    args: argparse.Namespace,
    daemon_bin: Path,
    resources: ExitStack,
) -> list[tuple[str, Any]]:
    """Attach one shared MQTT gateway and per-machine native daemons for all machines."""
    from simulation.cloud.mqtt_gateway import MqttGateway
    from simulation.cloud.mqtt_test_broker import ManagedMqttBroker

    primary = next(iter(machines.values()))
    mqtt_host, mqtt_port = args.mqtt_host, args.mqtt_port
    if mqtt_host is None:
        broker = ManagedMqttBroker()
        resources.callback(broker.stop)
        mqtt_host, mqtt_port = "127.0.0.1", broker.start()
        args = argparse.Namespace(**{**vars(args), "mqtt_host": mqtt_host, "mqtt_port": mqtt_port})
    gateway = MqttGateway(primary.repo, broker_host=mqtt_host, broker_port=mqtt_port)
    resources.callback(gateway.stop)
    gateway.start()
    return [
        (orch.device_uid, start_native_bridge(orch, args, daemon_bin, resources, gateway=gateway))
        for orch in machines.values()
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="SolarSweeper Digital Twin & Software-in-the-Loop (SIL) Runner"
    )
    parser.add_argument("--export-cad", action="store_true", help="Export STL/OBJ, URDF, MJCF, and Webots assets")
    parser.add_argument("--list-scenarios", action="store_true", help="List all registered scenarios")
    parser.add_argument("--scenario", type=str, help="Run a single scenario headless by ID (e.g. SCN-A03)")
    parser.add_argument("--run-all-scenarios", action="store_true", help="Run all 21 scenarios and emit verification reports")
    parser.add_argument("--report-dir", type=Path, default=Path(".artifacts/scenarios"),
                        help="Destination for new verification reports")
    parser.add_argument("--serve", action="store_true", help="Start the live Digital Twin WebGL & MQTT/REST backend")
    parser.add_argument("--host", type=str, default="127.0.0.1", help="HTTP bind host for --serve")
    parser.add_argument("--port", type=int, default=8080, help="HTTP bind port for --serve")
    parser.add_argument("--mqtt-host", help="Use an existing broker in C++ mode")
    parser.add_argument("--mqtt-port", type=int, default=1883, help="Port of the existing broker")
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
        help="Stage-1 gatekeeper threshold when --daemon-mode cpp is active",
    )
    parser.add_argument("--vision-profile", type=Path, help="Calibrated C++ vision profile")
    parser.add_argument("--native-operation-mode", choices=("sector_stepped", "continuous_sweep"),
                        help="Override the C++ daemon operation mode")
    parser.add_argument(
        "--no-gatekeeper",
        action="store_true",
        help="Disable Stage-1 gatekeeper when --daemon-mode cpp is active",
    )

    args = parser.parse_args(argv)
    if not 1 <= args.mqtt_port <= 65535:
        parser.error("--mqtt-port must be between 1 and 65535")
    if args.gatekeeper_threshold is not None and not 0 <= args.gatekeeper_threshold <= 1:
        parser.error("--gatekeeper-threshold must be between 0 and 1")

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
        return run_all_scenarios(args.report_dir)

    if args.scenario and not args.serve:
        sid = args.scenario.strip().upper()
        if sid not in SCENARIO_CATALOGUE:
            print(f"Unknown scenario '{sid}'. Valid IDs: {', '.join(sorted(SCENARIO_CATALOGUE.keys()))}", file=sys.stderr)
            return 2
        res = run_scenario_headless(SCENARIO_CATALOGUE[sid])
        print(json.dumps(res.to_dict(), indent=2))
        return 0 if res.passed else 1

    if args.serve:
        from simulation.cloud.broker_backend import create_multi_server

        sid = (args.scenario or os.environ.get("SOLAR_SIM_SCENARIO", "SCN-A03")).strip().upper()
        if sid not in SCENARIO_CATALOGUE:
            parser.error(f"unknown scenario {sid}; use --list-scenarios")
        if args.daemon_mode == "cpp" and os.name != "posix":
            parser.error("the native daemon bridge requires POSIX PTY support")
        native = args.daemon_mode == "cpp"
        if native:
            capstone_root = Path(os.environ.get("CAPSTONE_ROOT", "/home/ritwikg/Repository/capstone")).resolve()
            daemon_bin = capstone_root / "build" / "solar_edge_daemon"
            if not daemon_bin.is_file():
                parser.error(f"native daemon is missing: {daemon_bin} (set CAPSTONE_ROOT to its build checkout)")
            spec = SCENARIO_CATALOGUE[sid]
            if (spec.daemon_freeze_at_s is not None or spec.network_outage_at_s is not None
                or spec.remote_estop_at_s is not None or spec.packet_error_rate or spec.fleet_stress_nodes > 1):
                parser.error("this scenario requires the Python host timeline, virtual serial noise, or fleet workload")

        with ExitStack() as resources:
            server, machines, repo = create_multi_server(
                host=args.host, port=args.port, initial_scenario=sid, external_daemon=native,
            )
            resources.callback(repo.conn.close)
            for orch in machines.values():
                resources.callback(orch.close)
            resources.callback(server.server_close)
            processes = start_native_bridges(machines, args, daemon_bin, resources) if native else []

            url = f"http://{args.host}:{server.server_address[1]}/"
            print(
                f"SolarSweeper Digital Twin serving at {url} "
                f"(machines={','.join(machines.keys())}, initial scenario: {sid}, daemon={args.daemon_mode})"
            )
            print("Press Ctrl+C to stop.")
            try:
                if not processes:
                    server.serve_forever()
                else:
                    import signal

                    def stop_server(_signum: int, _frame: Any) -> None:
                        raise KeyboardInterrupt

                    previous_handler = signal.signal(signal.SIGTERM, stop_server)
                    resources.callback(signal.signal, signal.SIGTERM, previous_handler)
                    server.timeout = 0.25
                    while all(proc.poll() is None for _, proc in processes):
                        server.handle_request()
                    for uid, proc in processes:
                        if proc.poll() is not None:
                            print(f"Native daemon {uid} exited unexpectedly with code {proc.returncode}", file=sys.stderr)
                    return 1
            except KeyboardInterrupt:
                print("\nShutting down Digital Twin server...")
        return 0

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
