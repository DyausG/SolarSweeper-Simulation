"""Tests for MuJoCo 3D offscreen overhead camera renderer."""
from __future__ import annotations

import unittest
import numpy as np

from simulation.sim.config import load_baseline_config
from simulation.sim.environment import SolarPanelEnvironment
from simulation.sim.physics_3d import GantryPhysics3D
from simulation.sim.scenarios import SCENARIO_CATALOGUE

try:
    from simulation.edge.camera_mujoco import MujocoOverheadCamera, mujoco
except Exception:
    mujoco = None  # type: ignore[assignment]


@unittest.skipIf(mujoco is None, "mujoco package not installed")
class TestMujocoOverheadCamera(unittest.TestCase):
    def test_renders_rgb24_and_reflects_gantry_and_soiling_changes(self) -> None:
        cfg = load_baseline_config()
        cam = MujocoOverheadCamera(cfg)
        try:
            spec_clean = SCENARIO_CATALOGUE["SCN-A01"]
            env_clean = SolarPanelEnvironment(cfg, seed=spec_clean.seed)
            env_clean.reset(uniform_dust=0.0, patches=[], seed=spec_clean.seed)
            phys = GantryPhysics3D(cfg)
            phys.reset(start_x_mm=0.0, head_lifted=False)

            img_clean = cam.capture(env_clean, phys)
            self.assertEqual(img_clean.shape, (368, 640, 3))
            self.assertEqual(img_clean.dtype, np.uint8)

            # Moving gantry bridge changes rendered pixels
            phys.x_mm = 600.0
            img_moved = cam.capture(env_clean, phys)
            diff_move = float(np.mean(np.abs(img_moved.astype(np.float32) - img_clean.astype(np.float32))))
            self.assertGreater(diff_move, 2.0)

            # Dirty panel texture changes rendered pixels
            spec_dirty = SCENARIO_CATALOGUE["SCN-A03"]
            env_dirty = SolarPanelEnvironment(cfg, seed=spec_dirty.seed)
            env_dirty.reset(uniform_dust=spec_dirty.uniform_dust, patches=spec_dirty.patches, seed=spec_dirty.seed)
            img_dirty = cam.capture(env_dirty, phys)
            diff_soil = float(np.mean(np.abs(img_dirty.astype(np.float32) - img_moved.astype(np.float32))))
            self.assertGreater(diff_soil, 5.0)
        finally:
            cam.close()


if __name__ == "__main__":
    unittest.main()
