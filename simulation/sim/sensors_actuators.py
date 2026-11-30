"""Simulated sensors, electrical rails, fluid reservoir, safety chain K1,
and hardware watchdog (TPS3431) for HW-V1-A / EC01.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import numpy as np

from simulation.sim.config import BaselineConfig
from simulation.sim.physics_3d import GantryPhysics3D


@dataclass
class ElectricalFluidFaultConfig:
    """Configurable electrical, sensor, and fluid fault injection parameters."""

    estop_pressed: bool = False
    home_l_wire_break: bool = False
    home_r_wire_break: bool = False
    hard_chain_open: bool = False
    leak_detected: bool = False
    leak_at_s: float | None = None
    battery_initial_soc_pct: float = 95.0
    battery_internal_r_ohm: float = 0.08
    watchdog_hang_at_s: float | None = None
    sensor_noise_enabled: bool = True


class HardwarePlant:
    """Models electrical power distribution, safety interlock K1, TPS3431 watchdog,
    fluid pumps/reservoir, and noisy sensor feedback.
    """

    def __init__(self, cfg: BaselineConfig, seed: int = 42) -> None:
        self.cfg = cfg
        self.rng = np.random.default_rng(seed)
        self.faults = ElectricalFluidFaultConfig()

        # Power & energy state (CSB GP1272 12V 7.2Ah AGM)
        self.battery_soc_pct: float = 95.0
        self.battery_terminal_mV: int = 12720
        self.battery_protected_mV: int = 12650
        self.raw_mV: int = 12640
        self.rail5_mV: int = 5020
        self.rail12ctrl_mV: int = 12010
        self.rail12act_mV: int = 0
        self.battery_mA: int = 1050
        self.energy_consumed_Wh: float = 0.0
        self.roller_current_mA: int = 0

        # Safety relay K1 & watchdog TPS3431
        self.arm_requested: bool = False
        self.k1_energized: bool = False
        self.chain_ok: bool = True
        self.reset_button_pressed: bool = False
        self.wd_health: bool = True
        self.wd_timer_ms: float = 0.0
        self.wd_last_wdi_state: bool = False
        self.pico_reset_triggered: bool = False

        # Fluid reservoir & pumps
        self.reservoir_mL: float = cfg.reservoir_working_fill_mL
        self.water_ok: bool = True
        self.leak_adc_raw: int = 45
        self.pump_flows_mL_s: list[float] = [0.0, 0.0, 0.0]

        # Sensors
        self.as5600_estimated_um: int = 0
        self.home_left: bool = False
        self.home_right: bool = False
        self.roller_tach_hz: float = 0.0
        self.sim_time_s: float = 0.0

    def reset(self, initial_water_mL: float | None = None, battery_soc_pct: float = 95.0) -> None:
        self.sim_time_s = 0.0
        self.battery_soc_pct = battery_soc_pct
        self.energy_consumed_Wh = 0.0
        self.arm_requested = False
        self.k1_energized = False
        self.chain_ok = True
        self.reset_button_pressed = False
        self.wd_health = True
        self.wd_timer_ms = 0.0
        self.pico_reset_triggered = False
        self.rail12act_mV = 0
        self.reservoir_mL = self.cfg.reservoir_working_fill_mL if initial_water_mL is None else initial_water_mL
        self.water_ok = self.reservoir_mL > self.cfg.low_water_reserve_mL
        self.leak_adc_raw = 45
        self.pump_flows_mL_s = [0.0, 0.0, 0.0]

    def pulse_wdi(self, wdi_level: bool) -> None:
        """Register falling edge on GP20 (WDI) to reset the 230 ms TPS3431 watchdog."""
        if self.wd_last_wdi_state and not wdi_level and self.wd_health:
            self.wd_timer_ms = 0.0
        self.wd_last_wdi_state = wdi_level

    def apply_output_permissions(self, phys: GantryPhysics3D, arm_cmd: bool, wet_mask: int) -> None:
        """Apply ideal relay/gate permissions without advancing time or dosing.

        P0-A retains the existing instantaneous relay model. Rail capacitance
        and mechanical coast continue evolving in step(); neither is zeroed here.
        """
        self.chain_ok = (not self.faults.estop_pressed and not self.faults.hard_chain_open
                         and not phys.hard_limit_tripped and self.wd_health)
        self.arm_requested = arm_cmd
        self.k1_energized = bool(arm_cmd and self.chain_ok)
        for z in range(3):
            if (not self.k1_energized or not self.water_ok or self.faults.leak_detected
                    or not (wet_mask & (1 << z))):
                self.pump_flows_mL_s[z] = 0.0

    def step(
        self,
        phys: GantryPhysics3D,
        arm_cmd: bool,
        wet_mask: int,
        stepper_enabled: bool,
        dt_s: float,
    ) -> None:
        """Update safety chain, K1 coil, TPS3431 watchdog, battery, pumps, and sensor readings."""
        self.sim_time_s += dt_s
        dt_ms = dt_s * 1000.0
        cfg = self.cfg

        # Time-triggered leak injection
        if self.faults.leak_at_s is not None and self.sim_time_s >= self.faults.leak_at_s:
            self.faults.leak_detected = True

        # Watchdog freeze simulation (stop servicing WDI after trigger time)
        if self.faults.watchdog_hang_at_s is None or self.sim_time_s < self.faults.watchdog_hang_at_s:
            # Normal mainloop WDI pulse every ~20 ms
            self.wd_timer_ms = min(self.wd_timer_ms, 20.0)
        else:
            self.wd_timer_ms += dt_ms

        if self.wd_timer_ms >= cfg.external_watchdog_max_ms:
            self.wd_health = False
            self.pico_reset_triggered = True

        # Hard safety chain (NC mushroom E-stop + 4 NC hard overtravel switches + WD)
        self.apply_output_permissions(phys, arm_cmd, wet_mask)

        # Actuator rail 12_ACT rises quickly when K1 closes, bleeds down via 1k bleeders (<1V in 1s) when open
        if self.k1_energized:
            self.rail12act_mV = 12000
        else:
            self.rail12act_mV = int(round(self.rail12act_mV * math.exp(-dt_s / 0.18)))

        # Pumps (Kamoer NKP 12V)
        nominal_flow = cfg.pump_nominal_mL_min / 60.0
        active_pumps = 0
        for z in range(3):
            if self.k1_energized and self.water_ok and not self.faults.leak_detected and (wet_mask & (1 << z)):
                flow = min(nominal_flow, max(0.0, (self.reservoir_mL - cfg.low_water_reserve_mL) / max(dt_s, 1e-4)))
                self.pump_flows_mL_s[z] = flow
                self.reservoir_mL = max(0.0, self.reservoir_mL - flow * dt_s)
                active_pumps += 1
            else:
                self.pump_flows_mL_s[z] = 0.0

        self.water_ok = self.reservoir_mL > cfg.low_water_reserve_mL
        self.leak_adc_raw = 2850 if self.faults.leak_detected else 45

        # Electrical load & battery voltage model
        compute_w = cfg.params["compute_typ_W"] + cfg.params["logic_typ_W"]
        relay_w = cfg.params["relay_coil_W"] if self.k1_energized else 0.0
        stepper_w = (cfg.params["stepper_input_budget_W"] if (self.k1_energized and stepper_enabled) else 0.0)
        if phys.stepper_stalled and self.k1_energized:
            stepper_w += 8.0

        if not self.k1_energized or (abs(phys.roller_rpm) < 0.1 and not phys.roller_stalled):
            self.roller_current_mA = 0
        elif phys.roller_stalled:
            self.roller_current_mA = int(round(cfg.params["roller_current_limit_A"] * 1000.0 + 180.0))
        else:
            self.roller_current_mA = int(round(220.0 + phys.roller_torque_Nm * 1850.0))

        roller_w = 12.0 * (self.roller_current_mA / 1000.0)
        pumps_w = active_pumps * cfg.params["pump_design_W_each"]
        total_out_w = compute_w + relay_w + stepper_w + roller_w + pumps_w
        total_in_w = total_out_w / max(cfg.params["overall_conversion_eta"], 0.5)

        # Open-circuit AGM voltage curve (11.2V at 0% SoC to 12.8V at 100% SoC)
        v_oc = 11.2 + 1.6 * (self.battery_soc_pct / 100.0)
        est_i_a = total_in_w / max(v_oc, 9.0)
        v_term = max(8.5, v_oc - est_i_a * self.faults.battery_internal_r_ohm)
        v_prot = max(8.3, v_term - 0.07)

        self.battery_mA = int(round((total_in_w / max(v_term, 8.5)) * 1000.0))
        self.battery_terminal_mV = int(round(v_term * 1000.0))
        self.battery_protected_mV = int(round(v_prot * 1000.0))
        self.raw_mV = self.battery_protected_mV - 10
        self.rail5_mV = 5020 if v_prot >= 9.0 else int(round(5020 * (v_prot / 9.0)))
        self.rail12ctrl_mV = 12010 if v_prot >= 9.2 else int(round(12010 * (v_prot / 9.2)))

        d_wh = total_in_w * (dt_s / 3600.0)
        self.energy_consumed_Wh += d_wh
        batt_wh = cfg.battery_nominal_V * cfg.battery_nominal_Ah
        self.battery_soc_pct = max(0.0, self.battery_soc_pct - 100.0 * (d_wh / batt_wh))

        # Sensor outputs (with optional realistic quantization/Gaussian noise)
        noise_um = int(round(self.rng.normal(0.0, 22.0))) if self.faults.sensor_noise_enabled else 0
        # Note: AS5600 measures shaft rotation! If left belt slipped, shaft angle tracks right carriage.
        self.as5600_estimated_um = int(round(phys.right_x_mm * 1000.0)) + noise_um
        self.roller_tach_hz = abs(phys.roller_rpm) / 60.0

        # Home switches are NC to GND when clear, open (HIGH -> True tripped) at X <= 0.5 mm or wire break
        self.home_left = (phys.left_x_mm <= 0.5) or self.faults.home_l_wire_break
        self.home_right = (phys.right_x_mm <= 0.5) or self.faults.home_r_wire_break

    def snapshot(self) -> dict[str, Any]:
        return {
            "battery_soc_pct": round(self.battery_soc_pct, 2),
            "battery_terminal_mV": self.battery_terminal_mV,
            "battery_protected_mV": self.battery_protected_mV,
            "raw_mV": self.raw_mV,
            "rail5_mV": self.rail5_mV,
            "rail12ctrl_mV": self.rail12ctrl_mV,
            "rail12act_mV": self.rail12act_mV,
            "battery_mA": self.battery_mA,
            "roller_current_mA": self.roller_current_mA,
            "energy_consumed_Wh": round(self.energy_consumed_Wh, 4),
            "chain_ok": self.chain_ok,
            "k1_energized": self.k1_energized,
            "wd_health": self.wd_health,
            "reservoir_mL": round(self.reservoir_mL, 2),
            "water_ok": self.water_ok,
            "leak_detected": self.leak_adc_raw > 1000,
            "leak_adc_raw": self.leak_adc_raw,
            "home_left": self.home_left,
            "home_right": self.home_right,
            "as5600_estimated_um": self.as5600_estimated_um,
            "pump_flows_mL_s": [round(f, 3) for f in self.pump_flows_mL_s],
        }
