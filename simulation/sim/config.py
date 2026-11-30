"""Authoritative baseline configuration loader and telemetry schema validator."""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[2]
BASELINE_DIR = REPO_ROOT / "design-baseline" / "hardware-v1"
TOOLS_DIR = BASELINE_DIR / "tools"
SIM_ROOT = Path(__file__).resolve().parents[1]

if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))


@dataclass(frozen=True)
class BaselineConfig:
    """Loaded HW-V1-A / EC01 mechanical, electrical, fluid, and timing parameters."""

    revision: str
    params: dict[str, Any]
    calculations: dict[str, Any]
    telemetry_schema: dict[str, Any]
    commissioning_profile: dict[str, Any]

    # Extracted key engineering constants
    cleaning_width_mm: float = 630.0
    travel_mm: float = 1200.0
    rail_length_mm: float = 1500.0
    home_absolute_x_mm: float = 150.0
    hard_limit_offset_mm: float = 15.0
    belt_spacing_mm: float = 840.0
    belt_pitch_mm: float = 3.0
    drive_pulley_teeth: int = 20
    lead_mm_rev: float = 60.0
    microsteps: int = 16
    stepper_steps_rev: int = 200
    speed_mm_s: float = 25.0
    acceleration_mm_s2: float = 100.0
    sync_shaft_diameter_mm: float = 8.0
    sync_shaft_length_mm: float = 940.0
    steel_G_N_mm2: float = 74000.0
    belt_pretension_N: float = 15.0
    belt_EA_N: float = 29400.0
    head_pivot_arm_mm: float = 60.0
    roller_axis_z_mm: float = 24.0
    roller_finished_OD_mm: float = 50.0
    roller_manual_lift_mm: float = 10.0
    contact_target_N: float = 3.0
    contact_min_N: float = 2.0
    contact_max_N: float = 6.0
    spring_rate_each_N_mm: float = 0.15
    rolling_drag_assumed_N: float = 3.0
    hose_drag_assumed_N: float = 3.0
    head_drag_assumed_N: float = 3.0
    moving_mass_limit_kg: float = 3.0
    transmission_eta: float = 0.85
    applicator_x_offset_mm: float = 35.0
    pump_count: int = 3
    pump_nominal_mL_min: float = 55.0
    reservoir_working_fill_mL: float = 1000.0
    low_water_reserve_mL: float = 200.0
    battery_nominal_V: float = 12.0
    battery_nominal_Ah: float = 7.2
    battery_run_min_V: float = 11.5
    command_lease_ms: int = 250
    external_watchdog_max_ms: int = 230
    camera_height_mm: float = 1100.0
    camera_HFOV_deg: float = 66.0
    camera_VFOV_deg: float = 41.0
    emitters_y_mm: list[float] = field(default_factory=list)


def load_baseline_config() -> BaselineConfig:
    """Read parameters, analytical results, schema, and commissioning profile."""
    raw_params = json.loads((BASELINE_DIR / "parameters.json").read_text(encoding="utf-8"))
    p = {k: v["value"] for k, v in raw_params["parameters"].items()}
    calcs = json.loads((BASELINE_DIR / "calculations" / "results.json").read_text(encoding="utf-8"))
    schema = json.loads((BASELINE_DIR / "bench" / "telemetry-schema.json").read_text(encoding="utf-8"))
    comm = json.loads((BASELINE_DIR / "bench" / "commissioning-profile.json").read_text(encoding="utf-8"))

    return BaselineConfig(
        revision=str(raw_params["revision"]),
        params=p,
        calculations=calcs,
        telemetry_schema=schema,
        commissioning_profile=comm,
        cleaning_width_mm=float(p["cleaning_width_mm"]),
        travel_mm=float(p["travel_mm"]),
        rail_length_mm=float(p["rail_length_mm"]),
        home_absolute_x_mm=float(p["home_absolute_x_mm"]),
        hard_limit_offset_mm=float(p["hard_limit_offset_mm"]),
        belt_spacing_mm=float(p["belt_spacing_mm"]),
        belt_pitch_mm=float(p["belt_pitch_mm"]),
        drive_pulley_teeth=int(p["drive_pulley_teeth"]),
        lead_mm_rev=float(p["belt_pitch_mm"]) * int(p["drive_pulley_teeth"]),
        microsteps=int(p["microsteps"]),
        stepper_steps_rev=int(p["stepper_steps_rev"]),
        speed_mm_s=float(p["speed_mm_s"]),
        acceleration_mm_s2=float(p["acceleration_mm_s2"]),
        sync_shaft_diameter_mm=float(p["sync_shaft_diameter_mm"]),
        sync_shaft_length_mm=float(p["sync_shaft_length_mm"]),
        steel_G_N_mm2=float(p["steel_G_N_mm2"]),
        belt_pretension_N=float(p["belt_pretension_N"]),
        belt_EA_N=29400.0,
        head_pivot_arm_mm=float(p["head_pivot_arm_mm"]),
        roller_axis_z_mm=float(p["roller_axis_z_mm"]),
        roller_finished_OD_mm=float(p["roller_finished_OD_mm"]),
        roller_manual_lift_mm=float(p["roller_manual_lift_mm"]),
        contact_target_N=float(p["contact_target_N"]),
        contact_min_N=float(p["contact_min_N"]),
        contact_max_N=float(p["contact_max_N"]),
        spring_rate_each_N_mm=float(p["spring_rate_each_N_mm"]),
        rolling_drag_assumed_N=float(p["rolling_drag_assumed_N"]),
        hose_drag_assumed_N=float(p["hose_drag_assumed_N"]),
        head_drag_assumed_N=float(p["head_drag_assumed_N"]),
        moving_mass_limit_kg=float(p["moving_mass_limit_kg"]),
        transmission_eta=float(p["transmission_eta"]),
        applicator_x_offset_mm=float(p["applicator_x_offset_mm"]),
        pump_count=int(p["pump_count"]),
        pump_nominal_mL_min=float(p["pump_nominal_mL_min"]),
        reservoir_working_fill_mL=float(p["reservoir_working_fill_mL"]),
        low_water_reserve_mL=float(p["low_water_reserve_mL"]),
        battery_nominal_V=float(p["battery_nominal_V"]),
        battery_nominal_Ah=float(p["battery_nominal_Ah"]),
        battery_run_min_V=float(p["battery_run_min_V"]),
        command_lease_ms=int(p["command_lease_ms"]),
        external_watchdog_max_ms=int(p["external_watchdog_max_ms"]),
        camera_height_mm=float(p["camera_height_mm"]),
        camera_HFOV_deg=float(p["camera_HFOV_deg"]),
        camera_VFOV_deg=float(p["camera_VFOV_deg"]),
        emitters_y_mm=[float(v) for v in calcs["fluid"]["emitters_y_mm"]],
    )


def validate_telemetry_record(
    record: dict[str, Any],
    schema: dict[str, Any] | None = None,
    enforce_commissioning_zero_actuators: bool = False,
) -> list[str]:
    """Validate a host-merged telemetry record against ss.hw.v1.ec01 schema constraints."""
    if schema is None:
        schema = load_baseline_config().telemetry_schema

    errors: list[str] = []
    for req in schema.get("required", []):
        if req not in record:
            errors.append(f"Missing required field: {req}")

    if record.get("schema_version") != "ss.hw.v1.ec01":
        errors.append(f"Invalid schema_version: {record.get('schema_version')}")

    pos_sources = {"drive_shaft", "independent_linear", "unreferenced"}
    if record.get("position_source") not in pos_sources:
        errors.append(f"Invalid position_source: {record.get('position_source')}")

    if not isinstance(record.get("synthetic"), bool):
        errors.append("synthetic must be boolean")
    if not isinstance(record.get("reference_valid"), bool):
        errors.append("reference_valid must be boolean")

    for int_field in ("boot_id", "session_id", "sample_id", "host_received_ns"):
        val = record.get(int_field)
        if not isinstance(val, int) or isinstance(val, bool) or val < 0:
            errors.append(f"{int_field} must be non-negative int")

    if not isinstance(record.get("faults"), list) or not all(isinstance(x, str) for x in record["faults"]):
        errors.append("faults must be list[str]")

    if enforce_commissioning_zero_actuators:
        if record.get("applied_wet_mask") != 0:
            errors.append("Commissioning schema requires applied_wet_mask == 0")
        if record.get("applied_roller_rpm") != 0:
            errors.append("Commissioning schema requires applied_roller_rpm == 0")

    return errors
