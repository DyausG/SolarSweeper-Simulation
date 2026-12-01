"""MQTT Gateway bridging Mosquitto (or EmbeddedMqttBroker) to TelemetryRepository
and tracking command_lifecycle state transitions for C++ solar_edge_daemon.
"""
from __future__ import annotations

import json
import threading
import time
from typing import Any

import paho.mqtt.client as mqtt

from simulation.cloud.broker_backend import TelemetryRepository


class MqttGateway:
    def __init__(
        self,
        repo: TelemetryRepository,
        broker_host: str = "127.0.0.1",
        broker_port: int = 1883,
        client_id: str = "sim-mqtt-gateway",
        topic_filter: str = "solarsweeper/+/telemetry/#",
    ) -> None:
        self.repo = repo
        self.broker_host = broker_host
        self.broker_port = broker_port
        self.topic_filter = topic_filter

        self._connected = threading.Event()
        self._lock = threading.Lock()
        self._cmd_seq = 0
        self._active_cmd_by_device: dict[str, str] = {}

        if hasattr(mqtt, "CallbackAPIVersion"):
            self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)
        else:
            self._client = mqtt.Client(client_id=client_id)

        self._client.on_connect = self._on_connect
        self._client.on_message = self._on_message
        self.messages_received: int = 0
        self.messages_deduped: int = 0

    def _on_connect(self, client: Any, userdata: Any, flags: Any, rc: Any, properties: Any = None) -> None:
        code = getattr(rc, "value", rc)
        if code == 0:
            client.subscribe(self.topic_filter, qos=1)
            self._connected.set()

    def _on_message(self, client: Any, userdata: Any, msg: Any) -> None:
        topic = str(msg.topic)
        parts = topic.split("/")
        device_uid = parts[1] if len(parts) >= 2 else "unknown"
        subtopic = "/".join(parts[2:]) if len(parts) >= 3 else ""

        try:
            payload = json.loads(msg.payload.decode("utf-8"))
        except Exception:
            return

        self.messages_received += 1
        if subtopic == "telemetry/alert":
            inserted = self.repo.insert_daemon_alert(device_uid, payload)
        else:
            inserted = self.repo.insert_daemon_telemetry(device_uid, topic, payload)
        if not inserted:
            self.messages_deduped += 1

        cmd_id = payload.get("command_id")
        if not cmd_id:
            with self._lock:
                cmd_id = self._active_cmd_by_device.get(device_uid)

        if cmd_id:
            cmd_id_str = str(cmd_id)
            state = str(payload.get("state", ""))
            estop_latched = bool(payload.get("estop_latched", False))
            if subtopic == "telemetry/status":
                if state in ("Error", "DISARMED") or estop_latched:
                    self.repo.update_command_lifecycle(cmd_id_str, "OUTPUTS_OFF")
                elif state in ("Inspection", "DryClean", "WetClean", "Sweeping", "Idle"):
                    self.repo.update_command_lifecycle(cmd_id_str, "DAEMON_ACKED")

    def mark_physically_settled(self, command_id: str) -> None:
        self.repo.update_command_lifecycle(command_id, "PHYSICALLY_SETTLED")

    def start(self, timeout_s: float = 5.0) -> None:
        self._client.connect(self.broker_host, self.broker_port, keepalive=15)
        self._client.loop_start()
        if not self._connected.wait(timeout=timeout_s):
            raise RuntimeError(f"MqttGateway failed to connect to {self.broker_host}:{self.broker_port}")

    def publish_command(
        self,
        device_uid: str,
        command: str,
        start_sector: int = 0,
        reason: str = "gateway_api",
        run_id: str = "sim-run-1",
    ) -> str:
        with self._lock:
            self._cmd_seq += 1
            cmd_id = str(time.time_ns() + self._cmd_seq)
            self._active_cmd_by_device[device_uid] = cmd_id

        self.repo.create_command_lifecycle(cmd_id, device_uid, command, reason=reason)
        topic = f"solarsweeper/{device_uid}/commands"
        payload = {
            "command": command,
            "command_id": cmd_id,
            "run_id": run_id,
            "start_sector": start_sector,
            "reason": reason,
        }
        qos = 2 if command in ("EMERGENCY_HALT", "ABORT") else 1
        info = self._client.publish(topic, json.dumps(payload), qos=qos, retain=False)
        info.wait_for_publish(timeout=2.0)
        self.repo.update_command_lifecycle(cmd_id, "MQTT_PUBLISHED")
        return cmd_id

    def stop(self) -> None:
        try:
            self._client.loop_stop()
            self._client.disconnect()
        except Exception:
            pass
