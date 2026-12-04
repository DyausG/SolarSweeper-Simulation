"""Exercise the stop evidence used by the shared simulator and dashboard stack."""
from __future__ import annotations

import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from simulation.cloud.broker_backend import DigitalTwinOrchestrator
from simulation.cloud.mqtt_gateway import MqttGateway
from simulation.edge.sim_pico_pty import SimPicoPtyBridge
from simulation.sim.pico_sil import KIND_ACK, OP_STATUS
import protocol as wire_protocol  # noqa: E402


class TestNativeStopEvidence(unittest.TestCase):
    def test_matching_stop_requires_fresh_complete_serial_sample(self):
        orch = DigitalTwinOrchestrator(external_daemon=True)
        self.addCleanup(orch.close)
        gateway = orch.mqtt_gateway = MqttGateway(orch.repo)
        bridge = orch._pty_bridge = SimPicoPtyBridge(orch.pico)
        pico = orch.pico
        pico.session_id = 17
        pico.uptime_ms = 500
        pico.state = "DISARMED"
        prefix = "solarsweeper/SS-BOT-01/"

        def publish(topic, payload, retain=False):
            gateway._on_message(None, None, SimpleNamespace(
                topic=prefix + topic, payload=json.dumps(payload).encode(), retain=retain,
            ))

        publish("cmd/abort", {"command_id": "discard"}, retain=True)
        self.assertIsNone(gateway.active_stop())
        publish("cmd/abort", {"command_id": "stop-1"})
        request_ns = gateway.active_stop()["requested_at_ns"]
        publish("cmd/abort", {"command_id": "stop-1"})
        self.assertEqual(gateway.active_stop()["requested_at_ns"], request_ns)
        status = {"command_id": "stop-1", "state": "Error", "estop_latched": True}
        publish("telemetry/status", {**status, "device_id": "different-device", "message_id": "1"})
        self.assertFalse(orch.get_state_payload(False)["stop_status"]["request_acknowledged"])
        publish("telemetry/status", {**status, "device_id": "SS-BOT-01", "message_id": "2"})
        result = orch.get_state_payload(False)["stop_status"]
        self.assertTrue(result["request_acknowledged"])
        self.assertFalse(result["outputs_confirmed"])

        fields = ({"st": "DISARMED", "ref": 0}, {"k1": 0}, {"wm": 0, "rc": 0, "en": 0})

        def sample(pages, observed_ns, sample_id=1, session=17):
            with patch("simulation.edge.sim_pico_pty.time.monotonic_ns", return_value=observed_ns):
                for page in pages:
                    request = wire_protocol.encode(OP_STATUS, {"page": page}, boot=pico.boot_id, session=session,
                                                   seq=page + 1, lease=0)
                    response = wire_protocol.encode(
                        OP_STATUS, {"ok": 1, "pg": page, "id": sample_id, "up": 500, **fields[page]},
                        boot=pico.boot_id, session=session, seq=page + 1, lease=0, kind=KIND_ACK,
                    )
                    bridge._observe_status(request, response)

        sample(range(3), request_ns + 50_000_000)
        self.assertIsNone(bridge.stop_observation(request_ns, request_ns + 70_000_000))
        sample((0, 1), request_ns + 120_000_000, sample_id=2)
        self.assertIsNone(bridge.stop_observation(request_ns, request_ns + 150_000_000))
        sample((2,), request_ns + 140_000_000, sample_id=2)
        with patch("simulation.cloud.broker_backend.time.monotonic_ns", return_value=request_ns + 160_000_000):
            result = orch._native_stop_status_locked(0.2)
        self.assertTrue(result["outputs_confirmed"])
        self.assertEqual(result["observation_identity"]["session_id"], "17")
        self.assertEqual(gateway.active_stop()["state"], "PHYSICALLY_SETTLED")
        self.assertIsNone(bridge.stop_observation(request_ns, request_ns + 700_000_000))
        pico.session_id = 18
        self.assertIsNone(bridge.stop_observation(request_ns, request_ns + 170_000_000))

    def test_native_mode_tracks_settling_without_workbench_start(self):
        orch = DigitalTwinOrchestrator(external_daemon=True)
        self.addCleanup(orch.close)
        orch.stop_background_loop()
        orch.pico.session_id = 19
        self.assertTrue(orch.get_state_payload(False)["physics_clock_running"])
        orch.phys.sim_time_s = 1.0
        orch.step_once()
        orch.phys.sim_time_s = 1.2
        orch.step_once()
        settling = orch.get_state_payload(False)["settling"]
        self.assertTrue(settling["physical_settled"])
        self.assertGreaterEqual(settling["quiet_for_ms"], 100)


if __name__ == "__main__":
    unittest.main()
