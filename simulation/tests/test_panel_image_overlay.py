"""Tests for overlaying real solar panel images onto the simulated world and ML pipeline."""
from __future__ import annotations

import json
import threading
import unittest
import urllib.request
from pathlib import Path

import numpy as np

from simulation.cloud.broker_backend import PANEL_IMAGE_ASSETS, create_server
from simulation.edge.camera_synth import SyntheticOverheadCamera
from simulation.edge.vision import SolarVisionPipeline
from simulation.sim.config import load_baseline_config
from simulation.sim.environment import SolarPanelEnvironment
from simulation.sim.physics_3d import GantryPhysics3D


class TestPanelImageOverlay(unittest.TestCase):
    def test_assets_exist_and_are_landscape_without_white_bg(self) -> None:
        self.assertEqual(set(PANEL_IMAGE_ASSETS.keys()), {"img:dirty", "img:soiled", "img:bird_droppings"})
        for key, png_path in PANEL_IMAGE_ASSETS.items():
            self.assertTrue(png_path.exists(), f"Missing PNG for {key}: {png_path}")
            npy_path = png_path.with_suffix(".npy")
            self.assertTrue(npy_path.exists(), f"Missing NPY for {key}: {npy_path}")
            arr = np.load(npy_path)
            self.assertEqual(arr.shape, (512, 1024, 3))
            self.assertEqual(arr.dtype, np.uint8)
            # Outer border should not be pure white
            self.assertLess(float(arr[0, :, :].mean()), 245.0)

    def test_synth_camera_and_vision_parse_real_images(self) -> None:
        cfg = load_baseline_config()
        env = SolarPanelEnvironment(cfg)
        env.reset()
        phys = GantryPhysics3D(cfg)
        cam = SyntheticOverheadCamera(cfg)
        vision = SolarVisionPipeline(cfg, cam)

        default_rgb = cam.capture(env, phys)
        roi = cam.panel_roi_bounds_px()

        for style_id, path in PANEL_IMAGE_ASSETS.items():
            cam.set_custom_panel_image(str(path))
            rgb = cam.capture(env, phys)
            self.assertEqual(rgb.shape, (368, 640, 3))
            diff = np.abs(
                rgb[roi["y0"] : roi["y1"], roi["x0"] : roi["x1"]].astype(np.float32)
                - default_rgb[roi["y0"] : roi["y1"], roi["x0"] : roi["x1"]].astype(np.float32)
            ).mean()
            self.assertGreater(diff, 8.0, f"Expected camera ROI change for {style_id}")

            report = vision.inspect(rgb, phys.x_mm, 100)
            self.assertIn(
                report.recommended_action,
                ("DRY_CLEAN", "WET_AND_DRY_CLEAN"),
                f"Expected ML pipeline to detect contamination on {style_id}, got {report.recommended_action}",
            )

        cam.set_custom_panel_image(None)

    def test_progressive_cleaning_wipes_visited_region_to_clean_panel(self) -> None:
        cfg = load_baseline_config()
        env = SolarPanelEnvironment(cfg)
        env.reset()
        phys = GantryPhysics3D(cfg)
        cam = SyntheticOverheadCamera(cfg)
        roi = cam.panel_roi_bounds_px()
        mid_x = (roi["x0"] + roi["x1"]) // 2

        cam.set_custom_panel_image(str(PANEL_IMAGE_ASSETS["img:dirty"]))
        before = cam.capture(env, phys)

        # Simulate roller having cleaned the left half of the panel
        env.visited_mask[:120, :] = True
        after = cam.capture(env, phys)

        left_diff = np.abs(
            after[roi["y0"] : roi["y1"], roi["x0"] : mid_x - 10].astype(np.float32)
            - before[roi["y0"] : roi["y1"], roi["x0"] : mid_x - 10].astype(np.float32)
        ).mean()
        right_diff = np.abs(
            after[roi["y0"] : roi["y1"], mid_x + 10 : roi["x1"]].astype(np.float32)
            - before[roi["y0"] : roi["y1"], mid_x + 10 : roi["x1"]].astype(np.float32)
        ).mean()
        self.assertGreater(left_diff, 15.0, "Visited half should visually wipe to clean panel")
        self.assertLess(right_diff, 6.0, "Unvisited half should remain dirty")

    def test_mujoco_camera_custom_panel_image(self) -> None:
        try:
            from simulation.edge.camera_mujoco import MujocoOverheadCamera
        except Exception as exc:
            self.skipTest(f"MuJoCo unavailable: {exc}")

        cfg = load_baseline_config()
        env = SolarPanelEnvironment(cfg)
        env.reset()
        phys = GantryPhysics3D(cfg)
        cam = MujocoOverheadCamera(cfg)
        try:
            default_rgb = cam.capture(env, phys)
            cam.set_custom_panel_image(str(PANEL_IMAGE_ASSETS["img:dirty"]))
            dirty_rgb = cam.capture(env, phys)
            self.assertEqual(dirty_rgb.shape, (368, 640, 3))
            self.assertGreater(np.abs(dirty_rgb.astype(np.float32) - default_rgb.astype(np.float32)).mean(), 5.0)
        finally:
            cam.close()

    def test_http_panel_image_endpoint_updates_state_and_camera(self) -> None:
        server, orch = create_server(host="127.0.0.1", port=0, initial_scenario="SCN-A03")
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/control/panel_image",
                data=json.dumps({"style": "img:bird_droppings"}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            self.assertTrue(body["ok"])
            self.assertEqual(body["panel_style"], "img:bird_droppings")

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/state?include_camera=0", timeout=5) as resp:
                state = json.loads(resp.read().decode("utf-8"))
            self.assertEqual(state["panel_style"], "img:bird_droppings")

            with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/camera", timeout=5) as resp:
                png_bytes = resp.read()
            self.assertTrue(png_bytes.startswith(b"\x89PNG"))
        finally:
            orch.stop_background_loop()
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main()
