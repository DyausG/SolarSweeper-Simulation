import unittest
from unittest.mock import patch

from simulation.sim.pico_sil import OP_MOVE_ABS
from simulation.sim.scenarios import SCENARIO_CATALOGUE, build_simulation_stack, run_scenario_headless


class ScenarioPerceptionRegression(unittest.TestCase):
    def test_heavy_dust_keeps_water_in_zone_b(self):
        spec = SCENARIO_CATALOGUE["SCN-A03"]
        _, env, phys, _, _, daemon = build_simulation_stack(spec)
        report = daemon.vision.inspect(daemon.camera.capture(env, phys), phys.x_mm, 0)
        self.assertEqual(report.wet_zone_mask, 0b010)
        result = run_scenario_headless(spec)
        self.assertTrue(result.passed, result.reasons)
        self.assertEqual(result.final_fsm_state, "COMPLETED")

    def test_glare_does_not_become_a_wetting_target(self):
        spec = SCENARIO_CATALOGUE["SCN-B01"]
        _, env, phys, _, _, daemon = build_simulation_stack(spec)
        report = daemon.vision.inspect(daemon.camera.capture(env, phys), phys.x_mm, 0)
        self.assertEqual(report.wet_zone_mask, 0)
        result = run_scenario_headless(spec)
        self.assertTrue(result.passed, result.reasons)
        self.assertEqual(result.env_metrics["water_delivered_mL"], 0)

    def test_unconfirmed_move_does_not_progress_the_cleaning_pass(self):
        _, _, _, _, pico, daemon = build_simulation_stack(SCENARIO_CATALOGUE["SCN-A02"])
        self.assertTrue(daemon.start_job())
        for _ in range(600):
            pico.step(0.02)
            daemon.step()
            if daemon.fsm_state == "DRY_CLEANING":
                break
        self.assertEqual(daemon.fsm_state, "DRY_CLEANING")
        send = daemon._send_cmd

        def lose_move_reply(opcode, *args, **kwargs):
            return None if opcode == OP_MOVE_ABS else send(opcode, *args, **kwargs)

        with patch.object(daemon, "_send_cmd", side_effect=lose_move_reply):
            daemon.step()
            self.assertEqual(daemon.fsm_state, "COMPLETING")
            self.assertEqual(daemon._last_error_code, "MOVE_UNCONFIRMED")
            for _ in range(80):
                pico.step(0.02)
                daemon.step()
        self.assertEqual(daemon.fsm_state, "ERROR")
        self.assertEqual(daemon.metrics.passes_completed, 0)
        self.assertTrue(daemon.stop_status()["outputs_confirmed"])
