"""3D Multi-Body Gantry, Twin-Belt Drive, Sync-Shaft Torsion, Roller Contact,
and Mechanical Fault Dynamics for HW-V1-A / EC01.
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

from simulation.sim.config import BaselineConfig


@dataclass
class MechanicalFaultConfig:
    """Configurable mechanical failure injections."""

    obstacle_x_mm: float | None = None
    obstacle_drag_N: float = 85.0
    left_belt_slip_teeth: int = 0
    belt_slip_at_x_mm: float | None = None
    roller_jammed: bool = False
    roller_jam_at_s: float | None = None
    extra_drag_N: float = 0.0


class GantryPhysics3D:
    """Simulates rigid-body kinematics, belt compliance, shaft torsion,
    head pivot contact mechanics, and stall/slip dynamics.
    """

    def __init__(self, cfg: BaselineConfig) -> None:
        self.cfg = cfg
        self.faults = MechanicalFaultConfig()

        # Kinematic state (logical coordinates: X=0 at world X=150 mm)
        self.x_mm: float = 12.0  # start slightly positive of home until homed
        self.left_x_mm: float = self.x_mm
        self.right_x_mm: float = self.x_mm
        self.v_mm_s: float = 0.0
        self.a_mm_s2: float = 0.0

        # Twin-belt differential tracking (Left = -Y, Right = +Y)
        self.left_slip_offset_mm: float = 0.0
        self.belt_slip_triggered: bool = False
        self.shaft_angle_rad: float = self.x_mm / (cfg.lead_mm_rev / (2.0 * math.pi))
        self.shaft_twist_deg: float = 0.0
        self.elastic_skew_mm: float = 0.0
        self.yaw_skew_deg: float = 0.0

        # Belt span forces
        self.belt_tight_N: float = cfg.belt_pretension_N
        self.belt_slack_N: float = cfg.belt_pretension_N

        # Cleaning head & roller state
        self.head_lifted: bool = False
        self.head_pivot_deg: float = 0.0
        self.roller_rpm: float = 0.0
        self.roller_angle_rad: float = 0.0
        self.normal_contact_N: float = cfg.contact_target_N
        self.roller_torque_Nm: float = 0.0

        # Forces & motor torque
        self.drag_force_N: float = 0.0
        self.stepper_torque_Nm: float = 0.0
        self.stepper_stalled: bool = False
        self.roller_stalled: bool = False
        self.hard_limit_tripped: bool = False
        self.barrier_hit: bool = False

        # Internal timing
        self.sim_time_s: float = 0.0
        self.step_count_commanded: int = int(round(self.x_mm / (cfg.lead_mm_rev / (cfg.stepper_steps_rev * cfg.microsteps))))

    def reset(self, start_x_mm: float = 15.0, head_lifted: bool = False) -> None:
        """Reset physical state to repeatable initial conditions."""
        self.x_mm = float(start_x_mm)
        self.left_x_mm = self.x_mm
        self.right_x_mm = self.x_mm
        self.v_mm_s = 0.0
        self.a_mm_s2 = 0.0
        self.left_slip_offset_mm = 0.0
        self.belt_slip_triggered = False
        pitch_r = self.cfg.lead_mm_rev / (2.0 * math.pi)
        self.shaft_angle_rad = self.x_mm / pitch_r
        self.shaft_twist_deg = 0.0
        self.elastic_skew_mm = 0.0
        self.yaw_skew_deg = 0.0
        self.belt_tight_N = self.cfg.belt_pretension_N
        self.belt_slack_N = self.cfg.belt_pretension_N
        self.head_lifted = head_lifted
        self.head_pivot_deg = -math.degrees(math.asin(self.cfg.roller_manual_lift_mm / self.cfg.head_pivot_arm_mm)) if head_lifted else 0.0
        self.roller_rpm = 0.0
        self.roller_angle_rad = 0.0
        self.normal_contact_N = 0.0 if head_lifted else self.cfg.contact_target_N
        self.roller_torque_Nm = 0.0
        self.drag_force_N = 0.0
        self.stepper_torque_Nm = 0.0
        self.stepper_stalled = False
        self.roller_stalled = False
        self.hard_limit_tripped = False
        self.barrier_hit = False
        self.sim_time_s = 0.0
        self.step_count_commanded = int(round(self.x_mm / (self.cfg.lead_mm_rev / (self.cfg.stepper_steps_rev * self.cfg.microsteps))))

    def step(
        self,
        cmd_v_mm_s: float,
        cmd_roller_rpm: float,
        k1_energized: bool,
        stepper_enabled: bool,
        dt_s: float,
    ) -> None:
        """Advance 3D rigid-body, belt, shaft torsion, and contact physics by dt_s."""
        self.sim_time_s += dt_s
        cfg = self.cfg
        pitch_r_mm = cfg.lead_mm_rev / (2.0 * math.pi)
        pitch_r_m = pitch_r_mm * 0.001
        v_before = self.v_mm_s
        dx_mm = 0.0

        # Evaluate time-triggered roller jam
        if self.faults.roller_jam_at_s is not None and self.sim_time_s >= self.faults.roller_jam_at_s:
            self.faults.roller_jammed = True

        # Evaluate position-triggered belt tooth slip
        if (
            not self.belt_slip_triggered
            and self.faults.belt_slip_at_x_mm is not None
            and self.x_mm >= self.faults.belt_slip_at_x_mm
            and self.faults.left_belt_slip_teeth != 0
        ):
            self.belt_slip_triggered = True
            self.left_slip_offset_mm += self.faults.left_belt_slip_teeth * cfg.belt_pitch_mm

        # 1. Roller rotation & normal contact coupling (EC01 shear-force pivot mechanics)
        if not k1_energized or self.head_lifted:
            # Coast down if power removed
            self.roller_rpm *= math.exp(-3.5 * dt_s)
            if abs(self.roller_rpm) < 0.2:
                self.roller_rpm = 0.0
            self.roller_stalled = False
        elif self.faults.roller_jammed and abs(cmd_roller_rpm) > 0.1:
            self.roller_rpm = 0.0
            self.roller_stalled = True
        else:
            # First-order motor response (tau = 0.12 s)
            alpha = 1.0 - math.exp(-dt_s / 0.12)
            self.roller_rpm += (cmd_roller_rpm - self.roller_rpm) * alpha
            self.roller_stalled = False

        self.roller_angle_rad += (self.roller_rpm * 2.0 * math.pi / 60.0) * dt_s

        if self.head_lifted:
            self.head_pivot_deg = -math.degrees(math.asin(cfg.roller_manual_lift_mm / cfg.head_pivot_arm_mm))
            self.normal_contact_N = 0.0
            self.roller_torque_Nm = 0.0
        else:
            self.head_pivot_deg = 0.0
            mu = float(cfg.params.get("coupon_friction_coefficient", 0.6))
            # Shear drag direction affects normal force via 60 mm pivot arm (calculate.py lines 48-49)
            shear_ratio = mu * cfg.roller_axis_z_mm / cfg.head_pivot_arm_mm
            if abs(self.v_mm_s) > 0.1:
                sign = 1.0 if self.v_mm_s > 0 else -1.0
                self.normal_contact_N = cfg.contact_target_N / max(1.0 - sign * shear_ratio * 0.45, 0.5)
            else:
                self.normal_contact_N = cfg.contact_target_N
            roller_r_m = (cfg.roller_finished_OD_mm * 0.5) * 0.001
            if self.roller_stalled:
                self.roller_torque_Nm = 0.35
            elif abs(self.roller_rpm) > 0.1:
                self.roller_torque_Nm = mu * self.normal_contact_N * roller_r_m + 0.01
            else:
                self.roller_torque_Nm = 0.005

        # 2. Longitudinal resistance & obstacle contact
        head_drag = 0.0 if self.head_lifted else cfg.head_drag_assumed_N
        base_drag = cfg.rolling_drag_assumed_N + cfg.hose_drag_assumed_N + head_drag + self.faults.extra_drag_N
        obstacle_hit = False
        if self.faults.obstacle_x_mm is not None:
            if abs(self.x_mm - self.faults.obstacle_x_mm) <= 6.0 and abs(cmd_v_mm_s) > 0.05:
                base_drag += self.faults.obstacle_drag_N
                obstacle_hit = True

        # 3. Stepper drive motion & torque-stall boundary
        # 17HS19-2004S1 at 12V / 1.0 A RMS delivers ~0.36 Nm dynamic pull-out at 25 rpm
        max_pullout_torque_Nm = 0.36
        if not k1_energized or not stepper_enabled:
            # Unpowered coasting with viscous + Coulomb rolling drag deceleration
            if abs(self.v_mm_s) > 0.05:
                decel_mm_s2 = (base_drag / max(cfg.moving_mass_limit_kg, 0.5)) * 1000.0
                dv = decel_mm_s2 * dt_s
                if abs(self.v_mm_s) <= dv:
                    self.a_mm_s2 = -self.v_mm_s / max(dt_s, 1e-4)
                    self.v_mm_s = 0.0
                else:
                    sign = 1.0 if self.v_mm_s > 0 else -1.0
                    self.a_mm_s2 = -sign * decel_mm_s2
                    self.v_mm_s += self.a_mm_s2 * dt_s
            else:
                self.v_mm_s = 0.0
                self.a_mm_s2 = 0.0
            self.drag_force_N = base_drag if abs(self.v_mm_s) > 0 else 0.0
            self.stepper_torque_Nm = 0.0
            self.stepper_stalled = False
            if v_before != 0.0:
                coast_a = base_drag / max(cfg.moving_mass_limit_kg, 0.5) * 1000.0
                coast_s = min(dt_s, abs(v_before) / coast_a) if coast_a > 0 else dt_s
                dx_mm = v_before * coast_s - math.copysign(0.5 * coast_a * coast_s ** 2, v_before)
        else:
            desired_a = (cmd_v_mm_s - self.v_mm_s) / max(dt_s, 1e-3)
            # Integrate the configured bound, including signed reversals. This
            # remains an assumed drive model, not a measured pull-out curve.
            max_a = cfg.acceleration_mm_s2
            desired_a = max(-max_a, min(max_a, desired_a))
            inertial_N = cfg.moving_mass_limit_kg * abs(desired_a) * 0.001
            total_pull_N = base_drag + inertial_N
            req_torque_Nm = total_pull_N * pitch_r_m / cfg.transmission_eta

            if obstacle_hit or req_torque_Nm > max_pullout_torque_Nm:
                # Motor loses step sync and stalls while command steps may keep pulsing until MCU catches mismatch
                self.stepper_stalled = True
                self.v_mm_s = 0.0
                self.a_mm_s2 = 0.0
                self.drag_force_N = base_drag
                self.stepper_torque_Nm = max_pullout_torque_Nm
            else:
                self.stepper_stalled = False
                self.v_mm_s = v_before + desired_a * dt_s
                ramp_s = min(dt_s, abs((cmd_v_mm_s - v_before) / desired_a)) if desired_a else 0.0
                if ramp_s < dt_s:
                    self.v_mm_s = cmd_v_mm_s
                dx_mm = (v_before * ramp_s + 0.5 * desired_a * ramp_s ** 2
                         + self.v_mm_s * (dt_s - ramp_s))
                self.a_mm_s2 = (self.v_mm_s - v_before) / dt_s
                self.drag_force_N = total_pull_N
                self.stepper_torque_Nm = req_torque_Nm

            # Stepper command accumulator keeps ticking when commanded unless stopped
            microstep_mm = cfg.lead_mm_rev / (cfg.stepper_steps_rev * cfg.microsteps)
            self.step_count_commanded += int(round((cmd_v_mm_s * dt_s) / microstep_mm))

        # 4. Integrate position and physical end barriers (padded stops at logical -50 and +1250 mm)
        self.x_mm += dx_mm
        if self.x_mm <= -50.0:
            self.x_mm = -50.0
            self.v_mm_s = 0.0
            self.barrier_hit = True
        elif self.x_mm >= cfg.travel_mm + 50.0:
            self.x_mm = cfg.travel_mm + 50.0
            self.v_mm_s = 0.0
            self.barrier_hit = True
        else:
            self.barrier_hit = False

        # Hard limit switches sit +/-15 mm beyond logical [0, 1200]
        if self.x_mm <= -cfg.hard_limit_offset_mm or self.x_mm >= cfg.travel_mm + cfg.hard_limit_offset_mm:
            self.hard_limit_tripped = True
        else:
            self.hard_limit_tripped = False

        # 5. Shaft rotation, torsional twist, belt tension & carriage skew
        self.shaft_angle_rad = self.x_mm / pitch_r_mm
        J_mm4 = math.pi * (cfg.sync_shaft_diameter_mm ** 4) / 32.0
        # Torsion across belt spacing (840 mm) under half drawbar torque
        phi_rad = (self.stepper_torque_Nm * 0.5 * 1000.0 * cfg.belt_spacing_mm) / (cfg.steel_G_N_mm2 * J_mm4)
        self.shaft_twist_deg = math.degrees(phi_rad)
        self.elastic_skew_mm = phi_rad * pitch_r_mm

        self.belt_tight_N = cfg.belt_pretension_N + 0.5 * self.drag_force_N
        self.belt_slack_N = max(0.0, cfg.belt_pretension_N - 0.5 * self.drag_force_N)

        # Left/right carriage physical positions (slip offset + elastic skew)
        self.right_x_mm = self.x_mm
        self.left_x_mm = self.x_mm - self.left_slip_offset_mm - self.elastic_skew_mm
        diff_mm = self.right_x_mm - self.left_x_mm
        self.yaw_skew_deg = math.degrees(math.atan2(diff_mm, cfg.belt_spacing_mm))

    def snapshot(self) -> dict[str, Any]:
        """Return 3D kinematic & dynamic telemetry state."""
        return {
            "x_mm": round(self.x_mm, 3),
            "left_x_mm": round(self.left_x_mm, 3),
            "right_x_mm": round(self.right_x_mm, 3),
            "v_mm_s": round(self.v_mm_s, 3),
            "a_mm_s2": round(self.a_mm_s2, 3),
            "yaw_skew_deg": round(self.yaw_skew_deg, 4),
            "elastic_skew_mm": round(self.elastic_skew_mm, 4),
            "shaft_angle_rad": round(self.shaft_angle_rad, 4),
            "shaft_twist_deg": round(self.shaft_twist_deg, 4),
            "belt_tight_N": round(self.belt_tight_N, 2),
            "belt_slack_N": round(self.belt_slack_N, 2),
            "head_lifted": self.head_lifted,
            "head_pivot_deg": round(self.head_pivot_deg, 3),
            "roller_rpm": round(self.roller_rpm, 2),
            "roller_angle_rad": round(self.roller_angle_rad, 3),
            "normal_contact_N": round(self.normal_contact_N, 2),
            "drag_force_N": round(self.drag_force_N, 2),
            "stepper_torque_Nm": round(self.stepper_torque_Nm, 4),
            "stepper_stalled": self.stepper_stalled,
            "roller_stalled": self.roller_stalled,
            "hard_limit_tripped": self.hard_limit_tripped,
        }
