import unittest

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
