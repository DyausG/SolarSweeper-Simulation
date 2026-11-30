"""Independent P0-A output/motion regressions; no CAD or baseline writers.

Set P0A_TRACE_DIR to a NEW evidence directory to retain raw JSON traces.
Fixture setup uses the virtual wire and operator reset; no physical I/O exists here.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from simulation.cloud.broker_backend import DigitalTwinOrchestrator
from simulation.sim.config import load_baseline_config
from simulation.sim.physics_3d import GantryPhysics3D
from simulation.sim.pico_sil import (
    KIND_ACK, OP_DISARM, OP_FAULT_ACK, OP_KEEPALIVE, OP_MOVE_ABS,
    OP_ROLLER, OP_STOP, OP_WET_ZONES,
)
from simulation.sim.scenarios import ScenarioSpec, build_simulation_stack
import protocol

DT = 0.02


def observation(p, hw, phys):
    """Unrounded independent plant truth; never used to control the fixture."""
    return dict(t_ms=p.uptime_ms, state=p.state, faults=sorted(p.latched_faults),
                arm=p.arm_cmd, stepper_enabled=p.stepper_enabled,
                cmd_v=p.cmd_v_mm_s, cmd_rpm=p.cmd_roller_rpm, wet_mask=p.cmd_wet_mask,
                reference=p.reference_valid, k1=hw.k1_energized,
                rail_mV=hw.rail12act_mV, flows=list(hw.pump_flows_mL_s),
                x_mm=phys.x_mm, v_mm_s=phys.v_mm_s, a_mm_s2=phys.a_mm_s2,
                roller_rpm=phys.roller_rpm, reservoir_mL=hw.reservoir_mL)


class TestP0A(unittest.TestCase):
    def setUp(self):
        self.cfg = load_baseline_config()
        self.traces = {}

    def tearDown(self):
        dest = os.environ.get('P0A_TRACE_DIR')
        if dest:
            directory = Path(dest)
            directory.mkdir(parents=True, exist_ok=True)
            (directory / (self._testMethodName + '.json')).write_text(
                json.dumps(self.traces, indent=2), encoding='utf-8')

    def send(self, d, op, payload=None, lease=180):
        reply = d._send_cmd(op, payload or {}, lease_ms=lease)
        self.assertIsNotNone(reply)
        self.assertEqual(reply['kind'], KIND_ACK, reply)
        return reply

    def moving(self, orch=None, *, direction=1):
        if orch is None:
            _, env, phys, hw, p, d = build_simulation_stack(
                ScenarioSpec('P0A-FIXTURE', 'A', 'P0-A fixture', 'wire/homing fixture'), self.cfg)
        else:
            env, phys, hw, p, d = orch.env, orch.phys, orch.hw, orch.pico, orch.daemon
        hw.faults.sensor_noise_enabled = False
        self.assertTrue(d.start_job())
        for i in range(1000):
            if i % 3 == 0:
                self.send(d, OP_KEEPALIVE)
            p.step(DT)
            if p.state == 'READY_HOMED':
                break
        self.assertEqual(p.state, 'READY_HOMED')
        # A negative-direction stop fixture is explicitly placed away from home.
        # This fixture placement is evaluator setup, not controller feedback.
        if direction < 0:
            phys.x_mm = phys.left_x_mm = phys.right_x_mm = 500.0
        self.send(d, OP_WET_ZONES, {'mask': 7, 'ms': 5000, 'cal': 'synthetic-fixture'})
        self.send(d, OP_ROLLER, {'rpm': 25, 'max_ms': 10000})
        self.send(d, OP_MOVE_ABS, {'x_um': 1100000 if direction > 0 else 0,
                                 'v_um_s': 25000, 'a_um_s2': 100000})
        for i in range(30):
            if i % 3 == 0:
                self.send(d, OP_KEEPALIVE)
            p.step(DT)
        self.assertAlmostEqual(phys.v_mm_s, direction * 25)
        self.assertTrue(hw.k1_energized)
        self.assertGreater(phys.roller_rpm, 1)
        self.assertTrue(all(f > 0 for f in hw.pump_flows_mL_s))
        return env, phys, hw, p, d

    def record(self, name, p, hw, phys, steps=130, daemon=None):
        rows = self.traces.setdefault(name, [])
        rows.append(observation(p, hw, phys))
        for _ in range(steps):
            p.step(DT)
            if daemon:
                daemon.step()
            row = observation(p, hw, phys)
            if daemon:
                row['host_state'] = daemon.fsm_state
                row['stop_confirmation'] = getattr(daemon, 'stop_confirmation', 'MISSING')
            rows.append(row)
        return rows

    def assert_inhibited_and_settled(self, rows):
        final = rows[-1]
        self.assertFalse(final['arm'])
        self.assertFalse(final['k1'])
        self.assertFalse(final['stepper_enabled'])
        self.assertEqual(final['wet_mask'], 0)
        self.assertEqual(final['cmd_rpm'], 0)
        self.assertTrue(all(f == 0 for f in final['flows']))
        self.assertFalse(final['reference'])
        self.assertLess(final['rail_mV'], 1000)
        terminal = next(row for row in rows if row['state'] in ('FAULT', 'DISARMED'))
        self.assertGreaterEqual(final['t_ms'] - terminal['t_ms'], 2000,
                                'Observe at least two seconds after the applied terminal state')
        for row in rows[-6:]:
            self.assertLessEqual(abs(row['v_mm_s']), 0.1)
            self.assertLessEqual(abs(row['roller_rpm']), 0.2)
        first_open = next(row for row in rows if not row['k1'])
        rail_deadline = next(row for row in rows if row['t_ms'] >= first_open['t_ms'] + 1000)
        self.assertLess(rail_deadline['rail_mV'], 1000)
        after_open = [row for row in rows if row['t_ms'] >= first_open['t_ms']]
        self.assertTrue(all(not r['k1'] for r in after_open))
        self.assertTrue(all(r['cmd_rpm'] == 0 and r['wet_mask'] == 0 for r in after_open))

    def test_leak_cuts_permission_and_rails_keep_decaying(self):
        _, phys, hw, p, d = self.moving()
        hw.faults.leak_detected = True
        p.step(DT)
        rows = self.record('leak', p, hw, phys)
        self.assertIn('LEAK', rows[0]['faults'])
        self.assertFalse(rows[0]['k1'], 'Leak must drop K1 when detected, not just zero commands')
        self.assertGreater(rows[0]['roller_rpm'], 0.2, 'Outputs off is not physical rest')
        self.assert_inhibited_and_settled(rows)
        self.send(d, OP_FAULT_ACK, {'fault_id': 'ALL'}, lease=0)
        for _ in range(5): p.step(DT)
        self.assertFalse(p.arm_cmd, 'Acknowledgement must not resume a faulted job')

    def test_roller_jam_cuts_all_output_permission(self):
        _, phys, hw, p, _ = self.moving()
        hw_before = hw.sim_time_s
        phys.faults.roller_jammed = True
        rows = self.traces.setdefault('jam', [])
        for _ in range(130):
            p.step(DT)
            rows.append(observation(p, hw, phys))
        first = next(r for r in rows if 'ROLLER_JAM' in r['faults'])
        self.assertLessEqual(first['t_ms'] - round(hw_before * 1000), 100)
        self.assertFalse(first['k1'])
        self.assert_inhibited_and_settled(rows)

    def test_lease_stops_under_control_then_disarms(self):
        _, phys, hw, p, _ = self.moving()
        rows = self.record('lease', p, hw, phys)
        fault = next(r for r in rows if 'LEASE' in r['faults'])
        self.assertEqual(fault['cmd_rpm'], 0)
        self.assertEqual(fault['wet_mask'], 0)
        self.assertTrue(fault['arm'] and fault['stepper_enabled'], 'Healthy lease stop must decelerate before disabling')
        self.assertFalse(fault['reference'])
        self.assertAlmostEqual(rows[-1]['x_mm'] - fault['x_mm'], 3.125, delta=0.05)
        self.assert_inhibited_and_settled(rows)

    def test_disarm_is_controlled_in_both_directions(self):
        for direction in (1, -1):
            with self.subTest(direction=direction):
                _, phys, hw, p, d = self.moving(direction=direction)
                x0 = phys.x_mm
                reply = self.send(d, OP_DISARM, lease=0)
                rows = self.record('disarm_' + str(direction), p, hw, phys)
                self.assertEqual(reply['payload']['st'], 'STOPPING')
                self.assertTrue(rows[0]['arm'] and rows[0]['stepper_enabled'])
                self.assertTrue(all(f == 0 for f in rows[0]['flows']), 'Pump gates must change at request handling')
                self.assertEqual(rows[-1]['state'], 'DISARMED')
                self.assertAlmostEqual(direction * (rows[-1]['x_mm'] - x0), 3.125, delta=0.05)
                for a, b in zip(rows, rows[1:]):
                    self.assertLessEqual(abs(b['v_mm_s']-a['v_mm_s']), self.cfg.acceleration_mm_s2 * DT + 1e-9)
                    self.assertGreaterEqual(direction * b['v_mm_s'], -1e-9)
                self.assert_inhibited_and_settled(rows)

    def test_stop_event_waits_for_disable_and_does_not_claim_rest(self):
        _, phys, hw, p, d = self.moving()
        p.event_queue.clear()
        self.send(d, OP_STOP, lease=0)
        self.assertFalse(any(protocol.decode(f)['payload']['ev']=='OUTPUTS_OFF' for f in p.event_queue))
        rows = self.traces.setdefault('stop', [])
        for i in range(130):
            self.send(d, OP_KEEPALIVE)
            p.step(DT)
            rows.append(observation(p, hw, phys))
        self.assertTrue(any(protocol.decode(f)['payload']['ev']=='OUTPUTS_OFF' for f in p.event_queue))
        self.assertFalse(p.stepper_enabled)
        self.assertTrue(p.reference_valid)
        self.assertTrue(p.arm_cmd, 'STOP alone may retain ready permission; DISARM is separate')
        self.assertTrue(any(r['roller_rpm'] > 0.2 for r in rows))

    def test_repeated_stop_cannot_downgrade_fault_or_disarm(self):
        _, phys, hw, p, d = self.moving()
        self.send(d, OP_DISARM, lease=0)
        self.send(d, OP_STOP, lease=0)
        rows = self.record('stop_after_disarm', p, hw, phys)
        self.assertEqual(p.state, 'DISARMED')
        self.assert_inhibited_and_settled(rows)
        _, phys, hw, p, d = self.moving()
        hw.faults.leak_detected = True
        p.step(DT)
        self.send(d, OP_STOP, lease=0)
        self.send(d, OP_DISARM, lease=0)
        rows = self.record('stop_after_fault', p, hw, phys)
        self.assertEqual(p.state, 'FAULT')
        self.assert_inhibited_and_settled(rows)

    def test_hard_chain_overrides_controlled_stop(self):
        for cause in ('estop_pressed', 'hard_chain_open'):
            with self.subTest(cause=cause):
                _, phys, hw, p, d = self.moving()
                self.send(d, OP_DISARM, lease=0)
                setattr(hw.faults, cause, True)
                p.step(DT)
                rows = self.record(cause, p, hw, phys)
                self.assertFalse(rows[0]['k1'])
                self.assertEqual(rows[0]['state'], 'FAULT')
                self.assert_inhibited_and_settled(rows)

    def test_stop_without_following_disarm_cannot_hold_k1_after_lease_loss(self):
        _, phys, hw, p, d = self.moving()
        self.send(d, OP_STOP, lease=0)
        rows = self.record('stop_then_lost_disarm', p, hw, phys)
        self.assertIn('LEASE', p.latched_faults)
        self.assert_inhibited_and_settled(rows)

    def test_hard_overtravel_cuts_power_without_controlled_wait(self):
        _, phys, hw, p, _ = self.moving()
        phys.x_mm = self.cfg.travel_mm + self.cfg.hard_limit_offset_mm
        p.step(DT)
        rows = self.record('hard_overtravel', p, hw, phys)
        self.assertEqual(rows[0]['state'], 'FAULT')
        self.assertFalse(rows[0]['k1'])
        self.assert_inhibited_and_settled(rows)

    def test_acceleration_and_reversal_integrate_the_reported_bound(self):
        phys = GantryPhysics3D(self.cfg)
        phys.reset(500)
        rows = self.traces.setdefault('acceleration', [])
        for target in [25.0] * 20 + [-25.0] * 35:
            old_v = phys.v_mm_s
            phys.step(target, 0, True, True, DT)
            measured_a = (phys.v_mm_s-old_v)/DT
            rows.append(dict(target=target, v_mm_s=phys.v_mm_s, a_mm_s2=phys.a_mm_s2, measured_a=measured_a))
            self.assertLessEqual(abs(measured_a), self.cfg.acceleration_mm_s2+1e-9)
            self.assertAlmostEqual(phys.a_mm_s2, measured_a)
        self.assertAlmostEqual(phys.v_mm_s, -25)

    def test_remote_stop_requires_wire_confirmation(self):
        for disconnected in (False, True):
            with self.subTest(disconnected=disconnected):
                _, phys, hw, p, d = self.moving()
                d.serial.disconnected = disconnected
                d.trigger_remote_estop()
                self.assertEqual(d.fsm_state, 'EMERGENCY_STOP_PENDING')
                rows = self.record('remote_' + str(disconnected), p, hw, phys, daemon=d)
                self.assert_inhibited_and_settled(rows)
                self.assertEqual(d.fsm_state, 'EMERGENCY_STOP_PENDING' if disconnected else 'EMERGENCY_STOP')
                if disconnected:
                    # Independent truth says safe; host must not infer that from its private Pico object.
                    d.serial.disconnected = False
                    self.record('reconnected', p, hw, phys, steps=110, daemon=d)
                    self.assertEqual(d.fsm_state, 'EMERGENCY_STOP')

    def test_foreign_status_cannot_confirm_remote_stop(self):
        _, phys, hw, p, d = self.moving()
        exchange = d.serial.exchange
        def foreign(frame):
            reply = exchange(frame)
            if reply is not None:
                reply['session'] ^= 1
            return reply
        d.serial.exchange = foreign
        d.trigger_remote_estop()
        rows = self.record('foreign_status', p, hw, phys, daemon=d)
        self.assertEqual(d.fsm_state, 'EMERGENCY_STOP_PENDING')
        self.assert_inhibited_and_settled(rows)

    def test_stop_only_delivery_then_serial_loss_still_expires_ready_lease(self):
        _, phys, hw, p, d = self.moving()
        exchange = d.serial.exchange
        def stop_only(frame):
            if protocol.decode(frame)['opcode'] == OP_DISARM:
                d.serial.disconnected = True
                return None
            return exchange(frame)
        d.serial.exchange = stop_only
        d.trigger_remote_estop()
        rows = self.record('partial_stop_delivery', p, hw, phys, daemon=d)
        self.assertEqual(d.fsm_state, 'EMERGENCY_STOP_PENDING')
        self.assertIn('LEASE', p.latched_faults)
        self.assert_inhibited_and_settled(rows)

    def test_mixed_status_uptimes_and_nonzero_enable_cannot_confirm_stop(self):
        for field in ('up', 'en', 'rc'):
            with self.subTest(field=field):
                _, phys, hw, p, d = self.moving()
                exchange = d.serial.exchange
                def inconsistent(frame):
                    reply = exchange(frame)
                    request = protocol.decode(frame)
                    if reply and request['opcode'] == 0x20 and request['payload']['page'] == 2:
                        reply['payload'][field] = reply['payload'].get(field, 0) + 1
                    return reply
                d.serial.exchange = inconsistent
                d.trigger_remote_estop()
                rows = self.record('invalid_stop_' + field, p, hw, phys, daemon=d)
                self.assertEqual(d.fsm_state, 'EMERGENCY_STOP_PENDING')
                self.assert_inhibited_and_settled(rows)

    def test_old_consistent_status_cannot_confirm_a_new_stop(self):
        _, phys, hw, p, d = self.moving()
        exchange = d.serial.exchange
        def old_status(frame):
            reply = exchange(frame)
            if reply and protocol.decode(frame)['opcode'] == 0x20:
                reply['payload']['up'] = 0
            return reply
        d.serial.exchange = old_status
        d.trigger_remote_estop()
        rows = self.record('old_status', p, hw, phys, daemon=d)
        self.assertEqual(d.fsm_state, 'EMERGENCY_STOP_PENDING')
        self.assert_inhibited_and_settled(rows)

    def test_headless_runner_observes_after_terminal_state(self):
        from simulation.sim.scenarios import SCENARIO_CATALOGUE, run_scenario_headless
        for sid in ('SCN-A01', 'SCN-C03', 'SCN-D02', 'SCN-E02', 'SCN-F02'):
            with self.subTest(scenario=sid):
                result = run_scenario_headless(SCENARIO_CATALOGUE[sid], self.cfg)
                self.traces[sid] = result.to_dict()
                self.assertTrue(result.passed, result.reasons)
                self.assertGreaterEqual(result.extra['post_terminal_s'], 2.0)
                self.assertTrue(result.extra['terminal_settled'])
                self.assertFalse(result.hw_snapshot['k1_energized'])
                self.assertLess(result.hw_snapshot['rail12act_mV'], 1000)
                self.assertLessEqual(abs(result.phys_snapshot['v_mm_s']), 0.1)
                self.assertLessEqual(abs(result.phys_snapshot['roller_rpm']), 0.2)

    def test_background_clock_continues_after_normal_completion(self):
        orch = DigitalTwinOrchestrator('SCN-A01')
        self.addCleanup(orch.repo.conn.close)
        orch.start()
        for _ in range(800):
            orch.step_once(DT)
            if orch.daemon.fsm_state == 'COMPLETED': break
        self.assertEqual(orch.daemon.fsm_state, 'COMPLETED')
        before = orch.pico.uptime_ms
        calls = 0
        def stop_on_one_sleep(_):
            nonlocal calls
            calls += 1
            if calls >= 110: orch._stop_event.set()
        from unittest.mock import patch
        rows = self.traces.setdefault('background_completed', [])
        step = orch._step_locked
        def traced(dt):
            step(dt)
            rows.append(observation(orch.pico, orch.hw, orch.phys))
        orch._step_locked = traced
        with patch('simulation.cloud.broker_backend.time.sleep', stop_on_one_sleep):
            orch._run_loop()
        self.assertGreaterEqual(orch.pico.uptime_ms-before, 2000)
        self.assert_inhibited_and_settled(rows)

    def test_background_clock_continues_after_undelivered_estop(self):
        orch = DigitalTwinOrchestrator('SCN-A02')
        self.addCleanup(orch.repo.conn.close)
        self.moving(orch)
        orch.running = True
        orch.daemon.serial.disconnected = True
        orch.trigger_estop()
        rows = self.traces.setdefault('background_lost_stop', [])
        for _ in range(130):
            orch.step_once(DT)
            rows.append(observation(orch.pico, orch.hw, orch.phys))
        self.assertEqual(orch.daemon.fsm_state, 'EMERGENCY_STOP_PENDING')
        self.assert_inhibited_and_settled(rows)
        payload = orch.get_state_payload(False)
        self.assertFalse(payload['stop_status']['outputs_confirmed'])
        self.assertTrue(payload['settling']['physical_settled'])
        self.assertEqual(payload['settling']['source'], 'simulated_plant_truth')

    def test_pending_stop_is_not_recorded_as_completed_and_background_keeps_running(self):
        orch = DigitalTwinOrchestrator('SCN-A02')
        self.addCleanup(orch.repo.conn.close)
        self.moving(orch)
        orch.running = True
        orch.daemon.serial.disconnected = True
        orch.trigger_estop()
        rows = self.traces.setdefault('pending_background', [])
        original = orch._step_locked
        def traced(dt):
            original(dt)
            rows.append(observation(orch.pico, orch.hw, orch.phys))
        orch._step_locked = traced
        calls = 0
        def sleep(_):
            nonlocal calls
            calls += 1
            if calls >= 110: orch._stop_event.set()
        from unittest.mock import patch
        with patch('simulation.cloud.broker_backend.time.sleep', sleep):
            orch._run_loop()
        self.assert_inhibited_and_settled(rows)
        self.assertEqual(orch.daemon.fsm_state, 'EMERGENCY_STOP_PENDING')
        self.assertEqual(orch.repo.list_jobs(), [])
        orch.daemon.serial.disconnected = False
        for _ in range(12): orch.step_once(DT)
        self.assertEqual(orch.daemon.fsm_state, 'EMERGENCY_STOP')
        self.assertEqual([j['status'] for j in orch.repo.list_jobs()], ['EMERGENCY_STOP'])

    def test_independent_acceptance_rejects_unsafe_trace_mutations(self):
        import copy
        _, phys, hw, p, d = self.moving()
        self.send(d, OP_DISARM, lease=0)
        rows = self.record('mutation_control', p, hw, phys)
        self.assert_inhibited_and_settled(rows)
        for field, value in [('arm', True), ('k1', True), ('stepper_enabled', True),
                             ('cmd_rpm', 25), ('wet_mask', 7), ('flows', [1, 1, 1]),
                             ('reference', True), ('v_mm_s', 25), ('roller_rpm', 25), ('rail_mV', 12000)]:
            with self.subTest(field=field):
                bad = copy.deepcopy(rows)
                bad[-1][field] = value
                with self.assertRaises(AssertionError):
                    self.assert_inhibited_and_settled(bad)


if __name__ == '__main__':
    unittest.main()
