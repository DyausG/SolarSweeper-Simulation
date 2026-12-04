"""Complete 21-scenario deterministic catalogue (Groups A-F), headless SIL runner,
and automated engineering pass/fail verification engine.
"""
from __future__ import annotations

import math
import time
import tempfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from simulation.edge.camera_synth import SyntheticOverheadCamera
from simulation.edge.daemon import EdgeDaemon
from simulation.edge.vision import SolarVisionPipeline
from simulation.sim.config import BaselineConfig, load_baseline_config
from simulation.sim.environment import PatchSpec, SolarPanelEnvironment
from simulation.sim.physics_3d import GantryPhysics3D
from simulation.sim.pico_sil import PicoFirmwareSIL
from simulation.sim.sensors_actuators import HardwarePlant


@dataclass
class ScenarioSpec:
    scenario_id: str
    group: str
    name: str
    description: str
    seed: int = 42
    max_sim_s: float = 135.0
    start_x_mm: float = 15.0
    head_lifted: bool = False
    commissioning_mode: bool = False
    uniform_dust: float = 0.0
    patches: list[PatchSpec] = field(default_factory=list)
    initial_water_mL: float = 1000.0
    battery_soc_pct: float = 95.0
    battery_internal_r_ohm: float = 0.08
    roller_rpm: int = 25
    speed_mm_s: float = 25.0
    max_passes: int = 2
    # Perception / Lighting
    glare_enabled: bool = False
    glare_intensity: float = 0.0
    shadow_mask_type: str | None = None
    lens_occlusion: bool = False
    # Mechanical faults
    obstacle_x_mm: float | None = None
    left_belt_slip_teeth: int = 0
    belt_slip_at_x_mm: float | None = None
    roller_jam_at_s: float | None = None
    home_l_wire_break: bool = False
    # Fluid faults
    leak_at_s: float | None = None
    zone_clog_factor: list[float] = field(default_factory=lambda: [1.0, 1.0, 1.0])
    # Electrical & Comm faults
    watchdog_hang_at_s: float | None = None
    daemon_freeze_at_s: float | None = None
    daemon_freeze_ms: int = 0
    packet_error_rate: float = 0.0
    # Fleet / Software faults
    network_outage_at_s: float | None = None
    network_outage_duration_s: float = 0.0
    remote_estop_at_s: float | None = None
    fleet_stress_nodes: int = 1
    evaluator: Callable[["ScenarioRunResult"], tuple[bool, list[str]]] | None = None


@dataclass
class ScenarioRunResult:
    scenario_id: str
    group: str
    name: str
    passed: bool
    reasons: list[str]
    sim_duration_s: float
    wall_duration_s: float
    final_fsm_state: str
    final_pico_state: str
    boot_id: int
    latched_faults: list[str]
    env_metrics: dict[str, Any]
    phys_snapshot: dict[str, Any]
    hw_snapshot: dict[str, Any]
    daemon_metrics: dict[str, Any]
    vision_report: dict[str, Any] | None
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "scenario_id": self.scenario_id,
            "group": self.group,
            "name": self.name,
            "passed": self.passed,
            "reasons": self.reasons,
            "sim_duration_s": round(self.sim_duration_s, 2),
            "wall_duration_s": round(self.wall_duration_s, 3),
            "final_fsm_state": self.final_fsm_state,
            "final_pico_state": self.final_pico_state,
            "boot_id": self.boot_id,
            "latched_faults": self.latched_faults,
            "env_metrics": self.env_metrics,
            "phys_snapshot": self.phys_snapshot,
            "hw_snapshot": self.hw_snapshot,
            "daemon_metrics": self.daemon_metrics,
            "vision_report": self.vision_report,
            "extra": self.extra,
        }


class ScenarioTimeline:
    """Schedule host-side virtual faults on scenario time in both run modes."""

    def __init__(self, spec: ScenarioSpec) -> None:
        self.spec = spec
        self.elapsed_s = 0.0

    def advance(self, dt_s: float, daemon: EdgeDaemon) -> None:
        before = self.elapsed_s
        self.elapsed_s = round(before + dt_s, 9)
        spec = self.spec

        def crossed(at_s: float | None) -> bool:
            return at_s is not None and (before < at_s <= self.elapsed_s or before == at_s == 0)

        if crossed(spec.daemon_freeze_at_s):
            daemon.daemon_frozen_until_ms = daemon.pico.uptime_ms + spec.daemon_freeze_ms
        if crossed(spec.remote_estop_at_s):
            daemon.trigger_remote_estop()
        if crossed(spec.network_outage_at_s):
            daemon.network_outage = True
        if spec.network_outage_at_s is not None and crossed(spec.network_outage_at_s + spec.network_outage_duration_s):
            daemon.network_outage = False


class FleetLoad:
    """Independent EC01 nodes advance in lockstep on one deterministic simulation clock."""

    WINDOW_S = 5.0

    def __init__(self, count: int, cfg: BaselineConfig, publish: Callable[[dict[str, Any]], None] | None = None):
        self.nodes: list[EdgeDaemon] = []
        self.elapsed_s = 0.0
        self.telemetry_count: int | None = None
        self._quiet_s = 0.0
        for index in range(count):
            node_spec = ScenarioSpec(f"FLEET-{index + 1:02d}", "F", "Fleet node", "",
                                     seed=100 + index, uniform_dust=0.3)
            *_, daemon = build_simulation_stack(node_spec, cfg=cfg, telemetry_callback=publish,
                                               device_uid=node_spec.scenario_id)
            daemon.start_job()
            self.nodes.append(daemon)

    @property
    def finished(self) -> bool:
        return self.telemetry_count is not None

    def stop(self, emergency: bool = False) -> None:
        if emergency:
            if not self.finished:
                self.telemetry_count = sum(node.metrics.telemetry_count for node in self.nodes)
            for node in self.nodes:
                node.trigger_remote_estop()
            return
        if self.finished:
            return
        self.telemetry_count = sum(node.metrics.telemetry_count for node in self.nodes)
        for node in self.nodes:
            node.request_stop()

    def step(self, dt_s: float) -> None:
        self.elapsed_s = round(self.elapsed_s + dt_s, 9)
        for node in self.nodes:
            node.pico.step(dt_s)
            node.step()
        if self.elapsed_s >= self.WINDOW_S:
            self.stop()
        quiet = self.finished and all(
            not node.pico.arm_cmd and not node.pico.hw.k1_energized
            and not node.pico.stepper_enabled and node.pico.hw.rail12act_mV < 1000
            and abs(node.pico.phys.v_mm_s) <= 0.1 and abs(node.pico.phys.roller_rpm) <= 0.2
            and all(flow == 0 for flow in node.pico.hw.pump_flows_mL_s)
            for node in self.nodes
        )
        self._quiet_s = self._quiet_s + dt_s if quiet else 0.0

    @property
    def settled(self) -> bool:
        return self._quiet_s >= 0.1 - 1e-9


def build_simulation_stack(
    spec: ScenarioSpec,
    cfg: BaselineConfig | None = None,
    telemetry_callback: Callable[[dict[str, Any]], None] | None = None,
    cache_path: Path | None = None,
    device_uid: str = "SS-BOT-01",
) -> tuple[BaselineConfig, SolarPanelEnvironment, GantryPhysics3D, HardwarePlant, PicoFirmwareSIL, EdgeDaemon]:
    """Instantiate and wire the complete cyber-physical simulation stack for a scenario."""
    if cfg is None:
        cfg = load_baseline_config()

    env = SolarPanelEnvironment(cfg, seed=spec.seed)
    env.reset(uniform_dust=spec.uniform_dust, patches=spec.patches, seed=spec.seed)
    env.zone_clog_factor = list(spec.zone_clog_factor)
    env.glare_enabled = spec.glare_enabled
    env.glare_intensity = spec.glare_intensity
    env.shadow_mask_type = spec.shadow_mask_type
    env.lens_occlusion = spec.lens_occlusion

    phys = GantryPhysics3D(cfg)
    phys.reset(start_x_mm=spec.start_x_mm, head_lifted=spec.head_lifted)
    phys.faults.obstacle_x_mm = spec.obstacle_x_mm
    phys.faults.left_belt_slip_teeth = spec.left_belt_slip_teeth
    phys.faults.belt_slip_at_x_mm = spec.belt_slip_at_x_mm
    phys.faults.roller_jam_at_s = spec.roller_jam_at_s

    hw = HardwarePlant(cfg, seed=spec.seed)
    hw.reset(initial_water_mL=spec.initial_water_mL, battery_soc_pct=spec.battery_soc_pct)
    hw.faults.home_l_wire_break = spec.home_l_wire_break
    hw.faults.leak_at_s = spec.leak_at_s
    hw.faults.battery_internal_r_ohm = spec.battery_internal_r_ohm
    hw.faults.watchdog_hang_at_s = spec.watchdog_hang_at_s

    pico = PicoFirmwareSIL(
        cfg=cfg,
        phys=phys,
        hw=hw,
        env=env,
        commissioning_mode=spec.commissioning_mode,
    )
    camera = SyntheticOverheadCamera(cfg, seed=spec.seed)
    vision = SolarVisionPipeline(cfg, camera)
    daemon = EdgeDaemon(
        cfg=cfg,
        pico=pico,
        camera=camera,
        vision=vision,
        env=env,
        telemetry_callback=telemetry_callback,
        cache_path=cache_path,
        device_uid=device_uid,
    )
    daemon.serial.packet_error_rate = spec.packet_error_rate
    return cfg, env, phys, hw, pico, daemon


def run_scenario_headless(spec: ScenarioSpec, cfg: BaselineConfig | None = None) -> ScenarioRunResult:
    """Execute a scenario deterministically at 50 Hz (dt=0.02s) in headless mode."""
    t_wall0 = time.perf_counter()
    delivered_msgs: list[dict[str, Any]] = []
    # Headless runs must not overwrite original evidence or another run's cache.
    cache_tmp = tempfile.TemporaryDirectory(prefix="solarsweeper-scenario-")
    cache_file = Path(cache_tmp.name) / f"tmp_cache_{spec.scenario_id}.jsonl"
    if cache_file.exists():
        cache_file.unlink()

    cfg, env, phys, hw, pico, daemon = build_simulation_stack(
        spec,
        cfg=cfg,
        telemetry_callback=lambda r: delivered_msgs.append(r),
        cache_path=cache_file,
    )

    fleet = FleetLoad(spec.fleet_stress_nodes, cfg) if spec.fleet_stress_nodes > 1 else None
    if fleet is None:
        daemon.start_job(roller_rpm=spec.roller_rpm, speed_mm_s=spec.speed_mm_s, max_passes=spec.max_passes)

    dt_s = 0.02
    sim_s = 0.0
    timeline = ScenarioTimeline(spec)

    terminal_at_s: float | None = None
    quiet_since_s: float | None = None
    terminal_settled = False
    max_steps = int((spec.max_sim_s + 10.0) / dt_s)
    for _ in range(max_steps):
        timeline.advance(dt_s, daemon)
        sim_s = timeline.elapsed_s
        if fleet is not None:
            fleet.step(dt_s)
            if fleet.settled or sim_s >= spec.max_sim_s:
                break
            continue

        pico.step(dt_s)
        daemon.step()

        # A job label must not terminate the physical settling observation.
        if daemon.fsm_state in ("COMPLETED", "ERROR", "EMERGENCY_STOP"):
            if terminal_at_s is None:
                terminal_at_s = sim_s
            quiet = (not pico.arm_cmd and not hw.k1_energized and not pico.stepper_enabled
                     and pico.cmd_wet_mask == 0 and pico.cmd_roller_rpm == 0
                     and abs(phys.v_mm_s) <= 0.1 and abs(phys.roller_rpm) <= 0.2
                     and all(f == 0 for f in hw.pump_flows_mL_s))
            if not quiet:
                quiet_since_s = None
            elif quiet_since_s is None:
                quiet_since_s = sim_s
            terminal_settled = (quiet_since_s is not None and sim_s - quiet_since_s >= 0.1 - 1e-9
                                and hw.rail12act_mV < 1000)
            # Wait if outage still needs to recover for SCN-F01
            if spec.network_outage_at_s is not None and sim_s < spec.network_outage_at_s + spec.network_outage_duration_s + 0.5:
                continue
            if sim_s - terminal_at_s >= 2.0 - 1e-9 and terminal_settled:
                break
            if sim_s - terminal_at_s >= 10.0 - 1e-9:
                break
        elif terminal_at_s is None and sim_s >= spec.max_sim_s:
            daemon.request_stop(timeout=True)

    if cache_file.exists():
        cache_file.unlink()

    extra: dict[str, Any] = {
        "mqtt_delivered_count": len(delivered_msgs),
        "terminal_at_s": terminal_at_s,
        "post_terminal_s": round(sim_s - terminal_at_s, 3) if terminal_at_s is not None else 0.0,
        "terminal_settled": terminal_settled,
        "settling_source": "simulated_plant_truth",
        "stop_status": daemon.stop_status(),
    }
    if fleet is not None:
        extra["fleet_nodes_simulated"] = len(fleet.nodes)
        extra["fleet_total_telemetry_msgs"] = fleet.telemetry_count or 0
        extra["fleet_settled"] = fleet.settled
        extra["fleet_schema_errors"] = sum(node.metrics.schema_validation_errors for node in fleet.nodes)

    res = ScenarioRunResult(
        scenario_id=spec.scenario_id,
        group=spec.group,
        name=spec.name,
        passed=False,
        reasons=[],
        sim_duration_s=sim_s,
        wall_duration_s=time.perf_counter() - t_wall0,
        final_fsm_state=daemon.fsm_state,
        final_pico_state=pico.state,
        boot_id=pico.boot_id,
        latched_faults=sorted(pico.latched_faults.keys()),
        env_metrics=env.metrics(),
        phys_snapshot=phys.snapshot(),
        hw_snapshot=hw.snapshot(),
        daemon_metrics={
            "command_count": daemon.metrics.command_count,
            "keepalive_count": daemon.metrics.keepalive_count,
            "telemetry_count": daemon.metrics.telemetry_count,
            "cached_telemetry_count": daemon.metrics.cached_telemetry_count,
            "replayed_telemetry_count": daemon.metrics.replayed_telemetry_count,
            "schema_validation_errors": daemon.metrics.schema_validation_errors,
            "passes_completed": daemon.metrics.passes_completed,
            "serial_retries": daemon.serial.retries,
            "corrupted_tx": daemon.serial.corrupted_tx,
        },
        vision_report=daemon.last_vision.to_dict() if daemon.last_vision else None,
        extra=extra,
    )

    if spec.evaluator is not None:
        ok, reasons = spec.evaluator(res)
    else:
        ok, reasons = (res.daemon_metrics["schema_validation_errors"] == 0, [])
    res.passed = ok
    res.reasons = reasons
    if terminal_at_s is not None and not terminal_settled:
        res.passed = False
        res.reasons.append("P0-A: terminal outputs/rails/motion did not settle within observation limit")
    cache_tmp.cleanup()
    return res


def _eval_a01(r: ScenarioRunResult) -> tuple[bool, list[str]]:
    errs = []
    if r.final_fsm_state != "COMPLETED":
        errs.append(f"Expected COMPLETED, got {r.final_fsm_state}")
    if r.env_metrics["water_delivered_mL"] != 0.0:
        errs.append(f"Expected 0 water, got {r.env_metrics['water_delivered_mL']}")
    if r.daemon_metrics["passes_completed"] != 0:
        errs.append(f"Expected 0 cleaning passes on clean panel, got {r.daemon_metrics['passes_completed']}")
    if r.daemon_metrics["schema_validation_errors"] > 0:
        errs.append("Schema validation error detected")
    return (len(errs) == 0, errs)


def _eval_a02(r: ScenarioRunResult) -> tuple[bool, list[str]]:
    errs = []
    if r.final_fsm_state != "COMPLETED":
        errs.append(f"Expected COMPLETED, got {r.final_fsm_state}")
    if r.env_metrics["dust_removed_pct"] < 85.0:
        errs.append(f"Dust removed {r.env_metrics['dust_removed_pct']}% < 85%")
    if r.env_metrics["water_delivered_mL"] > 0.1:
        errs.append(f"Expected dry clean (0 mL), got {r.env_metrics['water_delivered_mL']} mL")
    return (len(errs) == 0, errs)


def _eval_a03(r: ScenarioRunResult) -> tuple[bool, list[str]]:
    errs = []
    if r.final_fsm_state != "COMPLETED":
        errs.append(f"Expected COMPLETED, got {r.final_fsm_state}")
    z = r.env_metrics["water_by_zone_mL"]
    if z[1] <= 0.5:
        errs.append("Zone B did not deliver water to stubborn bio-matter")
    if z[0] > 0.01 or z[2] > 0.01:
        errs.append(f"Unexpected water in Zone A/C: {z}")
    if r.env_metrics["overall_removed_pct"] < 85.0:
        errs.append(f"Overall removal {r.env_metrics['overall_removed_pct']}% < 85%")
    return (len(errs) == 0, errs)


def _eval_a04(r: ScenarioRunResult) -> tuple[bool, list[str]]:
    errs = []
    if r.final_fsm_state != "COMPLETED":
        errs.append(f"Expected COMPLETED, got {r.final_fsm_state}")
    if r.env_metrics["overall_removed_pct"] < 85.0:
        errs.append(f"Multi-pass removal {r.env_metrics['overall_removed_pct']}% < 85%")
    if r.daemon_metrics["passes_completed"] != 2:
        errs.append("Expected one reinspection-driven second cleaning pass")
    return (len(errs) == 0, errs)


def _eval_b01(r: ScenarioRunResult) -> tuple[bool, list[str]]:
    errs = []
    if r.final_fsm_state != "COMPLETED":
        errs.append(f"Expected COMPLETED, got {r.final_fsm_state}")
    if r.env_metrics["dust_removed_pct"] < 80.0:
        errs.append(f"Dust removal under glare {r.env_metrics['dust_removed_pct']}% < 80%")
    return (len(errs) == 0, errs)


def _eval_b02(r: ScenarioRunResult) -> tuple[bool, list[str]]:
    errs = []
    if r.final_fsm_state != "COMPLETED":
        errs.append(f"Expected COMPLETED, got {r.final_fsm_state}")
    if r.env_metrics["water_delivered_mL"] > 0.1:
        errs.append(f"Shadow triggered false water spray: {r.env_metrics['water_delivered_mL']} mL")
    return (len(errs) == 0, errs)


def _eval_b03(r: ScenarioRunResult) -> tuple[bool, list[str]]:
    errs = []
    if not r.vision_report or not r.vision_report["lens_occlusion_suspected"]:
        errs.append("Failed to detect camera lens occlusion blob")
    if r.daemon_metrics["passes_completed"] != 0:
        errs.append("Should abstain when lens is occluded")
    return (len(errs) == 0, errs)


def _eval_fault(expected_fault: str) -> Callable[[ScenarioRunResult], tuple[bool, list[str]]]:
    def _fn(r: ScenarioRunResult) -> tuple[bool, list[str]]:
        errs = []
        if expected_fault not in r.latched_faults:
            errs.append(f"Expected latched fault {expected_fault}, got {r.latched_faults}")
        if r.final_fsm_state not in ("ERROR", "EMERGENCY_STOP"):
            errs.append(f"Expected ERROR state, got {r.final_fsm_state}")
        return (len(errs) == 0, errs)
    return _fn


def _eval_c04(r: ScenarioRunResult) -> tuple[bool, list[str]]:
    errs = []
    if "LIMIT" not in r.latched_faults or r.final_fsm_state != "ERROR":
        errs.append(f"Expected LIMIT inhibition on wire break, got state={r.final_fsm_state}, faults={r.latched_faults}")
    if abs(r.phys_snapshot["x_mm"] - 15.0) > 1.0:
        errs.append(f"Moved despite home wire break: x={r.phys_snapshot['x_mm']}")
    return (len(errs) == 0, errs)


def _eval_d01(r: ScenarioRunResult) -> tuple[bool, list[str]]:
    errs = []
    if r.hw_snapshot["water_ok"]:
        errs.append("Expected water_ok to become False below 200 mL reserve")
    if r.hw_snapshot["reservoir_mL"] < 195.0:
        errs.append(f"Reservoir over-drained below reserve margin: {r.hw_snapshot['reservoir_mL']}")
    if r.final_fsm_state != "COMPLETED":
        errs.append(f"Expected dry completion after water reserve hit, got {r.final_fsm_state}")
    return (len(errs) == 0, errs)


def _eval_d02(r: ScenarioRunResult) -> tuple[bool, list[str]]:
    _, errs = _eval_fault("LEAK")(r)
    if r.env_metrics["water_delivered_mL"] <= 0:
        errs.append("Leak injection did not interrupt an active dose")
    return not errs, errs


def _eval_d03(r: ScenarioRunResult) -> tuple[bool, list[str]]:
    errs = []
    if r.env_metrics["water_by_zone_mL"][0] > 0.01:
        errs.append("Clogged Zone A should deliver 0 mL")
    if r.env_metrics["stubborn_removed_pct"] > 50.0:
        errs.append("Stubborn grime should remain largely uncleaned when nozzle clogged")
    if r.final_fsm_state != "COMPLETED":
        errs.append(f"Expected bounded completion without infinite loop, got {r.final_fsm_state}")
    if r.daemon_metrics["passes_completed"] != 2:
        errs.append("Expected a bounded repeat pass after the clogged dose")
    return (len(errs) == 0, errs)


def _eval_e03(r: ScenarioRunResult) -> tuple[bool, list[str]]:
    errs = []
    if r.boot_id < 2:
        errs.append(f"Expected MCU boot_id increment after TPS3431 watchdog reset, got {r.boot_id}")
    if "WATCHDOG_RESET" not in r.latched_faults:
        errs.append(f"Expected WATCHDOG_RESET fault latched, got {r.latched_faults}")
    if r.hw_snapshot["k1_energized"]:
        errs.append("Relay K1 must drop on watchdog reset")
    return (len(errs) == 0, errs)


def _eval_e04(r: ScenarioRunResult) -> tuple[bool, list[str]]:
    errs = []
    if r.daemon_metrics["corrupted_tx"] == 0:
        errs.append("Expected simulated CRC corruptions")
    if r.final_fsm_state != "COMPLETED":
        errs.append(f"Expected recovery via retries to COMPLETED, got {r.final_fsm_state}")
    return (len(errs) == 0, errs)


def _eval_f01(r: ScenarioRunResult) -> tuple[bool, list[str]]:
    errs = []
    if r.daemon_metrics["cached_telemetry_count"] == 0:
        errs.append("No telemetry cached during outage")
    if r.daemon_metrics["replayed_telemetry_count"] != r.daemon_metrics["cached_telemetry_count"]:
        errs.append("Replay count did not match cached count")
    if r.extra["mqtt_delivered_count"] != r.daemon_metrics["telemetry_count"]:
        errs.append("Lost telemetry records across outage")
    return (len(errs) == 0, errs)


def _eval_f02(r: ScenarioRunResult) -> tuple[bool, list[str]]:
    errs = []
    if r.final_fsm_state != "EMERGENCY_STOP":
        errs.append(f"Expected EMERGENCY_STOP, got {r.final_fsm_state}")
    if r.hw_snapshot["k1_energized"]:
        errs.append("K1 must be de-energized on supervisory E-Stop")
    return (len(errs) == 0, errs)


def _eval_f03(r: ScenarioRunResult) -> tuple[bool, list[str]]:
    errs = []
    if r.extra.get("fleet_nodes_simulated", 0) != 50:
        errs.append("Did not simulate 50 fleet nodes")
    if r.extra.get("fleet_total_telemetry_msgs", 0) < 2000:
        errs.append("Insufficient fleet telemetry throughput")
    if not r.extra.get("fleet_settled") or r.extra.get("fleet_schema_errors"):
        errs.append("Fleet did not settle cleanly or emitted invalid telemetry")
    return (len(errs) == 0, errs)


SCENARIO_CATALOGUE: dict[str, ScenarioSpec] = {
    "SCN-A01": ScenarioSpec(
        scenario_id="SCN-A01", group="A", name="Nominal Baseline Clean",
        description="Pristine panel; inspection abstains from cleaning with 0 water used.",
        uniform_dust=0.0, evaluator=_eval_a01,
    ),
    "SCN-A02": ScenarioSpec(
        scenario_id="SCN-A02", group="A", name="Uniform Light Atmospheric Dust",
        description="Uniform light dust (0.25); dry roller sweep removes >85% with 0 mL water.",
        uniform_dust=0.25, evaluator=_eval_a02,
    ),
    "SCN-A03": ScenarioSpec(
        scenario_id="SCN-A03", group="A", name="Heavy Dust + Localized Zone B Bio-Matter",
        description="Heavy dust (0.75) + stubborn bio-matter in Zone B; targets Zone B pump only.",
        uniform_dust=0.75,
        patches=[PatchSpec(x_mm=520.0, y_mm=315.0, radius_mm=50.0, stubborn=0.90)],
        evaluator=_eval_a03,
    ),
    "SCN-A04": ScenarioSpec(
        scenario_id="SCN-A04", group="A", name="Multi-Pass Progressive Cleaning",
        description="Heavy crust + stubborn deposits in Zones A & C requiring multi-pass reinspection.",
        uniform_dust=0.80,
        patches=[
            PatchSpec(x_mm=350.0, y_mm=110.0, radius_mm=45.0, stubborn=0.92),
            PatchSpec(x_mm=850.0, y_mm=520.0, radius_mm=45.0, stubborn=0.92),
        ],
        max_passes=2, max_sim_s=220.0, evaluator=_eval_a04,
    ),
    "SCN-B01": ScenarioSpec(
        scenario_id="SCN-B01", group="B", name="Sun Glare & Diagonal Reflection",
        description="High-intensity diagonal solar glare across panel during dusty inspection.",
        uniform_dust=0.35, glare_enabled=True, glare_intensity=0.85, evaluator=_eval_b01,
    ),
    "SCN-B02": ScenarioSpec(
        scenario_id="SCN-B02", group="B", name="Partial Tree Shadow Cast",
        description="Sharp dark tree shadow across Zone A on clean panel; zero false water activation.",
        uniform_dust=0.0, shadow_mask_type="tree_branches", evaluator=_eval_b02,
    ),
    "SCN-B03": ScenarioSpec(
        scenario_id="SCN-B03", group="B", name="Camera Lens Dust Occlusion",
        description="Stationary debris blob occluding camera lens; triggers abstention & sensor alert.",
        uniform_dust=0.30, lens_occlusion=True, evaluator=_eval_b03,
    ),
    "SCN-C01": ScenarioSpec(
        scenario_id="SCN-C01", group="C", name="Mid-Span Mechanical Obstruction",
        description="Rail block at X=600 mm stalls stepper; AS5600 divergence triggers DRIVER fault.",
        uniform_dust=0.30, obstacle_x_mm=600.0, evaluator=_eval_fault("DRIVER"),
    ),
    "SCN-C02": ScenarioSpec(
        scenario_id="SCN-C02", group="C", name="Timing Belt Tooth Slip / Skip",
        description="Left HTD3M belt slips 3 teeth (9 mm) at X=400 mm; triggers BELT_SKEW fault.",
        uniform_dust=0.30, left_belt_slip_teeth=3, belt_slip_at_x_mm=400.0, evaluator=_eval_fault("BELT_SKEW"),
    ),
    "SCN-C03": ScenarioSpec(
        scenario_id="SCN-C03", group="C", name="Roller Brush Jam",
        description="Trapped debris jams roller motor at 12 s; DRV8876 current spike trips ROLLER_JAM.",
        uniform_dust=0.30, roller_jam_at_s=12.0, evaluator=_eval_fault("ROLLER_JAM"),
    ),
    "SCN-C04": ScenarioSpec(
        scenario_id="SCN-C04", group="C", name="Home Limit Switch Wire Break",
        description="NC HOME_L switch wire break detected during homing; inhibits motion with LIMIT.",
        uniform_dust=0.30, home_l_wire_break=True, evaluator=_eval_c04,
    ),
    "SCN-D01": ScenarioSpec(
        scenario_id="SCN-D01", group="D", name="Reservoir Depletion During Cleaning",
        description="Reservoir starts at 201.5 mL; float switch cuts pumps at 200 mL reserve.",
        uniform_dust=0.40,
        patches=[PatchSpec(x_mm=500.0, y_mm=315.0, radius_mm=45.0, stubborn=0.85)],
        initial_water_mL=201.5, evaluator=_eval_d01,
    ),
    "SCN-D02": ScenarioSpec(
        scenario_id="SCN-D02", group="D", name="Fluid Line Rupture / Tray Leakage",
        description="A leak is injected during the first Zone B dose. The leak sensor inhibits the pumps and latches LEAK.",
        uniform_dust=0.40,
        patches=[PatchSpec(x_mm=100.0, y_mm=315.0, radius_mm=34.0, stubborn=0.90)],
        leak_at_s=12.4, evaluator=_eval_d02,
    ),
    "SCN-D03": ScenarioSpec(
        scenario_id="SCN-D03", group="D", name="Clogged Applicator Orifice (Zone A)",
        description="Zone A emitters 100% clogged; robot completes bounded retries without looping.",
        max_sim_s=260.0,
        uniform_dust=0.10,
        patches=[PatchSpec(x_mm=480.0, y_mm=105.0, radius_mm=45.0, stubborn=0.90)],
        zone_clog_factor=[0.0, 1.0, 1.0], evaluator=_eval_d03,
    ),
    "SCN-E01": ScenarioSpec(
        scenario_id="SCN-E01", group="E", name="Battery Voltage Brownout Under Load",
        description="The weak battery (2% SoC, high internal resistance) falls below the protected 11.5 V threshold.",
        uniform_dust=0.35, battery_soc_pct=2.0, battery_internal_r_ohm=0.60, evaluator=_eval_fault("RAIL"),
    ),
    "SCN-E02": ScenarioSpec(
        scenario_id="SCN-E02", group="E", name="Host-to-Pico Command Lease Expiry",
        description="Pi 5 daemon freezes 350 ms at 14 s; Pico 250 ms lease expires -> LEASE stop.",
        uniform_dust=0.35, daemon_freeze_at_s=14.0, daemon_freeze_ms=350, evaluator=_eval_fault("LEASE"),
    ),
    "SCN-E03": ScenarioSpec(
        scenario_id="SCN-E03", group="E", name="TPS3431 Hardware Watchdog Timeout",
        description="Firmware ISR hang stops WDI pulses; TPS3431 drops K1 & resets Pico boot_id.",
        uniform_dust=0.35, watchdog_hang_at_s=12.0, evaluator=_eval_e03,
    ),
    "SCN-E04": ScenarioSpec(
        scenario_id="SCN-E04", group="E", name="USB CDC Packet CRC Corruption",
        description="20% wire bit-corruption rate; CRC rejects bad frames and retries succeed.",
        uniform_dust=0.30, packet_error_rate=0.20, evaluator=_eval_e04,
    ),
    "SCN-F01": ScenarioSpec(
        scenario_id="SCN-F01", group="F", name="Network Drop & Disk-Backed Telemetry Cache",
        description="12 s MQTT outage caches 10 Hz telemetry offline and replays 100% on reconnect.",
        uniform_dust=0.30, network_outage_at_s=10.0, network_outage_duration_s=12.0, evaluator=_eval_f01,
    ),
    "SCN-F02": ScenarioSpec(
        scenario_id="SCN-F02", group="F", name="Supervisory Dashboard Emergency Stop",
        description="Remote UI E-Stop command at 14 s triggers immediate STOP + DISARM.",
        uniform_dust=0.30, remote_estop_at_s=14.0, evaluator=_eval_f02,
    ),
    "SCN-F03": ScenarioSpec(
        scenario_id="SCN-F03", group="F", name="Multi-Robot Fleet Stress (50 Nodes)",
        description="Runs 50 independent virtual nodes on one clock for five seconds, then stops and observes settling.",
        uniform_dust=0.25, max_sim_s=20.0, fleet_stress_nodes=50, evaluator=_eval_f03,
    ),
}
