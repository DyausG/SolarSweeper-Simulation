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
        self._active_stops: dict[str, str] = {}

        if hasattr(mqtt, "CallbackAPIVersion"):
            self._client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)
        else:
            self._client = mqtt.Client(client_id=client_id)

        self._client.on_connect = self._on_connect
        self._client.on_disconnect = self._on_disconnect
        self._client.on_subscribe = self._on_subscribe
        self._client.on_message = self._on_message
        self.messages_received: int = 0
        self.messages_deduped: int = 0

    def _on_connect(self, client: Any, userdata: Any, flags: Any, rc: Any, properties: Any = None) -> None:
        code = getattr(rc, "value", rc)
        if code == 0:
            client.subscribe([(self.topic_filter, 1), ("solarsweeper/+/cmd/abort", 2)])

    def _on_subscribe(self, client: Any, userdata: Any, mid: int, reasons: Any, properties: Any = None) -> None:
        if not any(getattr(reason, "value", reason) >= 128 for reason in reasons):
            self._connected.set()

    def _on_disconnect(self, client: Any, userdata: Any, *args: Any) -> None:
        self._connected.clear()

    @property
    def connected(self) -> bool:
        return self._connected.is_set()

    def active_stop(self, device_uid: str = "SS-BOT-01") -> dict[str, Any] | None:
        with self._lock:
            command_id = self._active_stops.get(device_uid)
        return self.repo.get_command_lifecycle(command_id, stale_after_ms=float("inf")) if command_id else None

    def _on_message(self, client: Any, userdata: Any, msg: Any) -> None:
        topic = str(msg.topic)
        parts = topic.split("/")
        device_uid = parts[1] if len(parts) >= 2 else "unknown"
        subtopic = "/".join(parts[2:]) if len(parts) >= 3 else ""

        try:
            payload = json.loads(msg.payload.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return
        if not isinstance(payload, dict):
            return

        if subtopic == "cmd/abort":
            command_id = payload.get("command_id")
            if not msg.retain and isinstance(command_id, str) and 0 < len(command_id) <= 64:
                self._record_stop(command_id, device_uid)
            return

        self.messages_received += 1
        if subtopic == "telemetry/alert":
            inserted = self.repo.insert_daemon_alert(device_uid, payload)
        else:
            inserted = self.repo.insert_daemon_telemetry(device_uid, topic, payload)
        if not inserted:
            self.messages_deduped += 1

        command_id = payload.get("command_id")
        if inserted and not msg.retain and command_id and subtopic == "telemetry/status":
            lifecycle = self.repo.get_command_lifecycle(str(command_id))
            if lifecycle and lifecycle["device_uid"] == device_uid:
                active = payload.get("state") in ("Inspection", "DryClean", "WetClean", "Sweeping")
                if lifecycle["command"] == "START_CYCLE" and active:
                    self.repo.update_command_lifecycle(str(command_id), "DAEMON_ACKED")
                if (lifecycle["command"] == "EMERGENCY_HALT" and device_uid == payload.get("device_id")
                        and payload.get("estop_latched") is True
                        and payload.get("state") in ("Error", "Hardware_Fault")):
                    # A latched daemon confirms the request. It cannot certify output inhibition.
                    self.repo.update_command_lifecycle(str(command_id), "DAEMON_ACKED")
        if (inserted and not msg.retain and device_uid == payload.get("device_id")
                and subtopic == "telemetry/status" and payload.get("state") == "Idle"
                and payload.get("estop_latched") is False):
            with self._lock:
                stop = self._active_stops.get(device_uid)
                if stop and command_id != stop:
                    record = self.repo.get_command_lifecycle(stop, stale_after_ms=float("inf"))
                    if record and record["acked_at_ns"] is not None:
                        self._active_stops.pop(device_uid, None)

    def _record_stop(self, command_id: str, device_uid: str) -> None:
        with self._lock:
            if self.repo.create_command_lifecycle(command_id, device_uid, "EMERGENCY_HALT"):
                self._active_stops[device_uid] = command_id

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

        abort = command in ("EMERGENCY_HALT", "ABORT")
        if abort:
            self._record_stop(cmd_id, device_uid)
        else:
            self.repo.create_command_lifecycle(cmd_id, device_uid, command, reason=reason)
        suffix = "cmd/abort" if abort else "commands"
        topic = f"solarsweeper/{device_uid}/{suffix}"
        payload = {
            "command": command,
            "command_id": cmd_id,
            "run_id": run_id,
            "start_sector": start_sector,
            "reason": reason,
        }
        qos = 2 if abort else 1
        info = self._client.publish(topic, json.dumps(payload), qos=qos, retain=False)
        info.wait_for_publish(timeout=2.0)
        if not info.is_published():
            raise RuntimeError("MQTT publish did not receive a broker acknowledgement")
        self.repo.update_command_lifecycle(cmd_id, "MQTT_PUBLISHED")
        return cmd_id

    def publish_maintenance(self, device_uid: str, payload: dict[str, Any]) -> None:
        if not self.connected:
            return
        topic = f"solarsweeper/{device_uid}/telemetry/maintenance"
        message = {"device_id": device_uid, "timestamp_ms": int(time.time() * 1000), **payload}
        self._client.publish(topic, json.dumps(message), qos=1, retain=False)

    def stop(self) -> None:
        try:
            self._client.disconnect()
            self._client.loop_stop()
        except Exception:
            pass
