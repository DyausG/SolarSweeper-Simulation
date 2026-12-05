import json
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import numpy as np

from simulation.cloud.broker_backend import MACHINE_SPECS, create_multi_server, create_server
from simulation.edge.camera_synth import SyntheticOverheadCamera


class WorkbenchControls(unittest.TestCase):
    def setUp(self):
        self.server, self.twin = create_server(port=0, initial_scenario="SCN-A02")
        self.server_thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.server_thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.addCleanup(self.twin.close)
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def post(self, action, **data):
        req = Request(self.base + "/api/control/" + action, method="POST",
                      data=json.dumps(data).encode(), headers={"Content-Type": "application/json"})
        try:
            with urlopen(req, timeout=4) as response:
                return response.status, json.load(response)
        except HTTPError as error:
            with error:
                return error.code, json.load(error)

    def state(self):
        return self.twin.get_state_payload(include_camera=False)

    def test_concurrent_starts_and_active_mutations(self):
        self.assertEqual(self.state()["interaction"]["phase"], "idle")
        with ThreadPoolExecutor(2) as pool:
            requests = [pool.submit(self.post, "start") for _ in range(2)]
            self.assertEqual(sorted(f.result()[0] for f in requests), [200, 409])
        self.assertEqual(self.post("load_scenario", scenario_id="SCN-A01")[0], 409)
        self.assertEqual(self.post("panel_image", style="poly")[0], 409)
        self.assertEqual(self.post("reset")[0], 409)

    def test_emergency_stop_while_paused_advances_world_until_inhibited(self):
        self.assertEqual(self.post("start")[0], 200)
        self.assertEqual(self.post("pause")[0], 200)
        self.assertEqual(self.state()["interaction"]["phase"], "paused")
        self.assertEqual(self.post("estop")[0], 200)
        self.twin.stop_background_loop()
        for _ in range(160):
            self.twin.step_once()
        state = self.state()
        self.assertFalse(state["world_paused"])
        self.assertEqual(state["interaction"]["phase"], "emergency_stopped")
        self.assertTrue(state["stop_status"]["outputs_confirmed"])
        self.assertTrue(state["settling"]["physical_settled"])
        self.assertFalse(state["hardware"]["k1_energized"])
        self.assertEqual(self.post("start")[0], 409)
        self.assertEqual(self.post("reset")[0], 200)

    def test_world_replacement_clears_manual_fault_and_rejects_delayed_start(self):
        old = self.state()["safety_snapshot"]["world"]
        self.assertEqual(self.post("panel_image", style="img:soiled")[0], 200)
        self.assertEqual(self.post("inject_fault", fault="leak")[0], 200)
        self.assertEqual(self.post("load_scenario", scenario_id="SCN-A03", world=old)[0], 200)
        self.assertEqual(self.post("start", world=old)[0], 409)
        self.assertEqual(self.post("load_scenario", scenario_id="unknown")[0], 400)
        self.assertEqual(self.post("inject_fault", fault="unknown")[0], 400)
        self.assertEqual(self.post("speed", multiplier="nan")[0], 400)
        state = self.state()
        self.assertEqual(state["sim_time_s"], 0)
        self.assertEqual(state["panel_style"], "mono")
        self.assertFalse(state["hardware"]["leak_detected"])
        self.assertEqual(state["latched_faults"], [])

    def test_unbound_stationary_estop_can_observe_inhibition_without_arming(self):
        self.assertEqual(self.post("estop")[0], 200)
        self.twin.stop_background_loop()
        for _ in range(30):
            self.twin.step_once()
        state = self.state()
        self.assertTrue(state["stop_status"]["outputs_confirmed"])
        self.assertNotEqual(state["safety_snapshot"]["session_id"], "0")
        self.assertFalse(state["hardware"]["k1_energized"])

    def test_viewer_capture_does_not_advance_perception_rng(self):
        reference = SyntheticOverheadCamera(self.twin.cfg, self.twin.spec.seed)
        self.twin.step_once()
        self.assertIsNone(self.twin.daemon.last_vision)
        env, phys = self.twin.env, self.twin.phys
        np.testing.assert_array_equal(reference.capture(env, phys), self.twin.daemon.camera.capture(env, phys))

    def test_native_publish_records_request_only(self):
        self.twin.stop_background_loop()
        self.twin.external_daemon = True
        self.twin.mqtt_gateway = Mock()
        self.twin.mqtt_gateway.active_stop.return_value = None
        self.twin.mqtt_gateway.publish_command.return_value = "command-42"
        self.twin._native_status = lambda: ("running", time.monotonic_ns())

        self.assertEqual(self.post("estop")[0], 200)
        state = self.state()
        self.twin.mqtt_gateway.publish_command.assert_called_once_with("SS-BOT-01", "EMERGENCY_HALT", start_sector=0)
        self.assertEqual(state["interaction"]["phase"], "stopping")
        self.assertEqual(state["stop_status"]["confirmation"], "REQUESTED")
        self.assertFalse(state["stop_status"]["request_acknowledged"])
        self.assertFalse(state["stop_status"]["outputs_confirmed"])


class MultiMachineWorkbenchTests(unittest.TestCase):
    def test_three_machines_independent_panel_images_and_controls(self):
        server, machines, repo = create_multi_server(port=0, initial_scenario="SCN-A03")
        server_thread = threading.Thread(target=server.serve_forever, daemon=True)
        server_thread.start()
        self.addCleanup(repo.conn.close)
        for orch in machines.values():
            self.addCleanup(orch.close)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = f"http://127.0.0.1:{server.server_address[1]}"

        with urlopen(base + "/api/machines", timeout=4) as response:
            payload = json.load(response)["machines"]
        self.assertEqual(
            [(m["machine_id"], m["device_uid"], m["panel_style"]) for m in payload],
            [(s["machine_id"], s["device_uid"], s["panel_style"]) for s in MACHINE_SPECS],
        )

        # Start EC02 independently; EC01 and EC03 must remain idle.
        req = Request(
            base + "/api/machines/ec02/control/start",
            method="POST",
            data=b"{}",
            headers={"Content-Type": "application/json"},
        )
        with urlopen(req, timeout=4) as response:
            self.assertTrue(json.load(response)["ok"])

        with urlopen(base + "/api/machines", timeout=4) as response:
            phases = {m["machine_id"]: m["interaction"]["phase"] for m in json.load(response)["machines"]}
        self.assertEqual(phases["ec01"], "idle")
        self.assertEqual(phases["ec02"], "running")
        self.assertEqual(phases["ec03"], "idle")

        with urlopen(base + "/api/machines/ec03/camera", timeout=4) as response:
            self.assertTrue(response.read().startswith(b"\x89PNG"))

        with urlopen(base + "/", timeout=4) as response:
            html = response.read().decode("utf-8")
        self.assertNotIn('data-feed="inspection"', html)
