"""Regression tests for Category 1 (PHY-01, PHY-02) and Category 2 (SIL-01..SIL-05) hardening."""
from __future__ import annotations

import math
import unittest

from simulation.sim.config import load_baseline_config
import protocol as wire_protocol
from simulation.sim.environment import SolarPanelEnvironment
from simulation.sim.physics_3d import GantryPhysics3D
from simulation.sim.pico_sil import (
    KIND_ACK,
    KIND_NACK,
    OP_ARM_PREPARE,
    OP_FAULT_ACK,
    OP_HELLO,
    OP_HOME,
    OP_KEEPALIVE,
    OP_MOVE_ABS,
    OP_SESSION_BIND,
    OP_WET_ZONES,
    PicoFirmwareSIL,
)
from simulation.sim.sensors_actuators import HardwarePlant


class TestPhySilHardening(unittest.TestCase):
    def _make_stack(
        self,
        *,
        head_lifted: bool = False,
        boot_inhibit_ms: int = 0,
        forbid_wet_while_moving: bool = False,
        battery_soc: float = 0.85,
    ):
        cfg = load_baseline_config()
        phys = GantryPhysics3D(cfg)
        phys.reset(head_lifted=head_lifted)
        phys.x_mm = 500.0
        phys.right_x_mm = 500.0
        phys.left_x_mm = 500.0
        hw = HardwarePlant(cfg)
        hw.reset()
        env = SolarPanelEnvironment(cfg)
        env.reset(uniform_dust=0.5)
        pico = PicoFirmwareSIL(
            cfg,
            phys,
            hw,
            env,
            boot_inhibit_ms=boot_inhibit_ms,
            forbid_wet_while_moving=forbid_wet_while_moving,
        )
        return cfg, phys, hw, env, pico

    def _send(self, pico: PicoFirmwareSIL, op: int, payload: dict, *, seq: int, session: int = 42, lease: int = 200):
        raw = wire_protocol.encode(op, payload, boot=pico.boot_id, session=session, seq=seq, lease=lease)
        return wire_protocol.decode(pico.handle_frame(raw))

    def _arm_and_home(self, pico: PicoFirmwareSIL, session: int = 42):
        seq = 1
        self._send(pico, OP_HELLO, {}, seq=seq, session=0, lease=0)
        seq += 1
        self._send(pico, OP_SESSION_BIND, {"sid": session}, seq=seq, session=session, lease=200)
        seq += 1
        ack = self._send(pico, OP_ARM_PREPARE, {}, seq=seq, session=session, lease=200)
        self.assertEqual(ack["kind"], KIND_ACK, ack)
        pico.trigger_physical_reset_edge()
        seq += 1
        self._send(pico, OP_HOME, {}, seq=seq, session=session, lease=200)
        seq += 1
        while pico.state == "HOMING":
            pico.step(0.02)
            self._send(pico, OP_KEEPALIVE, {}, seq=seq, session=session, lease=200)
            seq += 1
        self.assertEqual(pico.state, "READY_HOMED")
        return seq

    def test_phy01_stationary_zero_rpm_removes_zero_dust(self) -> None:
        _, _, _, env, _ = self._make_stack()
        initial_dust = float(env.dust_grid.sum())
        for _ in range(500):  # 10 s at 50 Hz
            env.step_cleaning(
                roller_x_mm=500.0,
                roller_rpm=0.0,
                contact_force_N=3.0,
                head_lifted=False,
                wet_mask=0,
                pump_flows_mL_s=[0.0, 0.0, 0.0],
                dt_s=0.02,
                gantry_v_mm_s=0.0,
            )
        self.assertAlmostEqual(float(env.dust_grid.sum()), initial_dust, places=6)

    def test_phy02_lifted_head_rotates_roller_upward_to_34mm(self) -> None:
        from pathlib import Path
        import xml.etree.ElementTree as ET

        cfg, phys, _, _, _ = self._make_stack(head_lifted=True)
        self.assertGreater(phys.head_pivot_deg, 0.0)
        theta = math.radians(phys.head_pivot_deg)
        # Under +Y right-handed rotation, offset (-arm_mm, 0, 0) lifts by +arm_mm * sin(theta)
        z_lift = cfg.roller_axis_z_mm + cfg.head_pivot_arm_mm * math.sin(theta)
        self.assertAlmostEqual(z_lift, 34.0, places=3)

        cad_dir = Path(__file__).resolve().parents[1] / "cad_assets"
        urdf_root = ET.parse(cad_dir / "solarsweeper.urdf").getroot()
        head_joint = urdf_root.find(".//joint[@name='head_pivot_joint']/limit")
        self.assertIsNotNone(head_joint)
        self.assertGreaterEqual(float(head_joint.attrib["upper"]), theta)

        mjcf_root = ET.parse(cad_dir / "solarsweeper_mjcf.xml").getroot()
        mjcf_joint = mjcf_root.find(".//joint[@name='head_lift']")
        self.assertIsNotNone(mjcf_joint)
        lo, hi = (float(v) for v in mjcf_joint.attrib["range"].split())
        self.assertLessEqual(lo, 0.0)
        self.assertGreaterEqual(hi, theta)

    def test_sil01_one_ms_wet_pulse_does_not_actuate_for_full_20ms(self) -> None:
        _, _, hw, _, pico = self._make_stack()
        seq = self._arm_and_home(pico)
        res0 = hw.reservoir_mL
        resp = self._send(pico, OP_WET_ZONES, {"mask": 1, "ms": 1, "cal": "approved"}, seq=seq)
        self.assertEqual(resp["kind"], KIND_ACK, resp)
        pico.step(0.02)
        pumped = res0 - hw.reservoir_mL
        # 1 ms of 55 mL/min (= 0.9167 mL/s) is ~0.000917 mL, far below 20 ms (~0.0183 mL)
        self.assertGreater(pumped, 0.0)
        self.assertLess(pumped, 0.003)
        self.assertEqual(pico.cmd_wet_mask, 0)

    def test_sil02_watchdog_trip_increments_boot_id_once_and_resets_uptime(self) -> None:
        _, _, hw, _, pico = self._make_stack()
        self._arm_and_home(pico)
        hw.faults.watchdog_hang_at_s = hw.sim_time_s + 0.02
        boot_before = pico.boot_id
        for _ in range(15):  # 300 ms (> 230 ms watchdog, < 2nd 460 ms period)
            pico.step(0.02)
        self.assertEqual(pico.boot_id, boot_before + 1)
        self.assertIn("WATCHDOG_RESET", pico.latched_faults)
        self.assertEqual(pico.state, "DISARMED")
        self.assertLess(pico.uptime_ms, 100)
        for _ in range(100):  # Observe several more watchdog periods.
            pico.step(0.02)
        self.assertEqual(pico.boot_id, boot_before + 1)
        self.assertGreater(pico.uptime_ms, 2000)
        self.assertIn("WATCHDOG_RESET", pico.latched_faults)
        self.assertNotIn("LIMIT", pico.latched_faults)
        self.assertFalse(pico.arm_cmd)
        self.assertFalse(hw.k1_energized)

    def test_sil03_enforces_11_5v_protected_battery_cutoff(self) -> None:
        _, _, hw, _, pico = self._make_stack()
        self._arm_and_home(pico)
        hw.battery_protected_mV = 11174  # 11.174 V < 11.5 V
        pico.step(0.02)
        self.assertIn("RAIL", pico.latched_faults)
        self.assertEqual(pico.state, "FAULT")

    def test_sil04_rejects_unapproved_cal_and_move_while_wet(self) -> None:
        _, _, _, _, pico = self._make_stack(forbid_wet_while_moving=True)
        seq = self._arm_and_home(pico)
        bad_cal = self._send(pico, OP_WET_ZONES, {"mask": 1, "ms": 100, "cal": "never-approved"}, seq=seq)
        self.assertEqual(bad_cal["kind"], KIND_NACK)
        self.assertEqual(bad_cal["payload"]["err"], "CALIBRATION")

        seq += 1
        good_wet = self._send(pico, OP_WET_ZONES, {"mask": 1, "ms": 500, "cal": "approved"}, seq=seq)
        self.assertEqual(good_wet["kind"], KIND_ACK)

        seq += 1
        move_while_wet = self._send(
            pico,
            OP_MOVE_ABS,
            {"x_um": 600000, "v_um_s": 25000, "a_um_s2": 100000},
            seq=seq,
        )
        self.assertEqual(move_while_wet["kind"], KIND_NACK)
        self.assertEqual(move_while_wet["payload"]["err"], "STATE")

    def test_sil05_boot_inhibit_and_active_leak_block_arm_prepare(self) -> None:
        _, _, hw, _, pico = self._make_stack(boot_inhibit_ms=500)
        self._send(pico, OP_HELLO, {}, seq=1, session=0, lease=0)
        self._send(pico, OP_SESSION_BIND, {"sid": 42}, seq=2, session=42, lease=200)
        early_arm = self._send(pico, OP_ARM_PREPARE, {}, seq=3, session=42, lease=200)
        self.assertEqual(early_arm["kind"], KIND_NACK)

        for _ in range(25):  # 500 ms
            pico.step(0.02)
        hw.leak_adc_raw = 2850
        leak_arm = self._send(pico, OP_ARM_PREPARE, {}, seq=4, session=42, lease=200)
        self.assertEqual(leak_arm["kind"], KIND_NACK)
        self.assertEqual(leak_arm["payload"]["err"], "LEAK")


if __name__ == "__main__":
    unittest.main()
