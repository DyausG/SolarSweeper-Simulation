import json
import logging
import math
import os
import ssl
from threading import Event, Lock
from time import monotonic

from paho.mqtt import client as mqtt

from . import config
from .store import now_ms

log = logging.getLogger(__name__)
POWER_FIELDS = ("powerKw", "expectedPowerKw", "voltage", "current", "panelTempC", "ambientTempC", "irradianceWm2")


def finite(value):
    return type(value) in (int, float) and abs(value) <= 1e12 and math.isfinite(value)


def valid_power(payload):
    return (
        all(finite(payload.get(key)) for key in POWER_FIELDS)
        and all(payload[key] >= 0 for key in ("powerKw", "expectedPowerKw", "voltage", "current", "irradianceWm2"))
        and type(payload.get("interval_seconds")) is int
        and 1 <= payload["interval_seconds"] <= 3600
    )


class MqttBridge:
    def __init__(self, store):
        self.store = store
        self.ready = Event()
        self.client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2,
            client_id=os.getenv("SOLAR_MQTT_CLIENT_ID", "solar-dashboard"),
            clean_session=False,
            manual_ack=True,
        )
        self.dispatch_lock = Lock()
        self.configure(self.client)
        self.client.on_connect = self.on_connect
        self.client.on_subscribe = self.on_subscribe
        self.client.on_disconnect = self.on_disconnect
        self.client.on_message = self.on_message

    @staticmethod
    def configure(client):
        user = os.getenv("SOLAR_MQTT_USER")
        if user:
            client.username_pw_set(user, os.getenv("SOLAR_MQTT_PASSWORD"))
        if os.getenv("SOLAR_MQTT_TLS") == "1":
            client.tls_set_context(ssl.create_default_context(cafile=os.getenv("SOLAR_MQTT_CA")))

    def start(self):
        self.client.connect_async(config.MQTT_HOST, config.MQTT_PORT, 15)
        self.client.loop_start()

    def close(self):
        self.client.disconnect()
        self.client.loop_stop()

    def on_connect(self, client, userdata, flags, reason, properties):
        if reason.is_failure:
            log.warning("MQTT connection refused: %s", reason)
            return
        if config.TOPICS:
            client.subscribe([(topic, 2) for topic in config.TOPICS])
        else:
            self.ready.set()

    def on_subscribe(self, client, userdata, mid, reasons, properties):
        if any(reason.is_failure for reason in reasons):
            log.error("MQTT broker denied one or more telemetry subscriptions")
            return
        self.ready.set()

    def on_disconnect(self, client, userdata, flags, reason, properties):
        self.ready.clear()

    def on_message(self, client, userdata, message):
        try:
            route = config.TOPICS.get(message.topic)
            if route and len(message.payload) <= 65536:
                entry, kind = route
                payload = json.loads(message.payload)
                if self.valid_message(entry, kind, payload):
                    self.store.ingest(entry, kind, payload)
        except (ValueError, TypeError, UnicodeError, OverflowError):
            log.warning("Invalid MQTT payload on %s", message.topic)
        except Exception:
            log.exception("MQTT message could not be persisted on %s", message.topic)
            # Reconnect with the same session for unacknowledged messages after storage recovers.
            client.disconnect()
            return
        if message.qos:
            client.ack(message.mid, message.qos)

    @staticmethod
    def valid_message(entry, kind, payload):
        if not isinstance(payload, dict) or payload.get("device_id") != entry.get("deviceId"):
            return False
        ts = payload.get("timestamp_ms")
        if type(ts) is not int or not 0 < ts <= now_ms() + 30_000:
            return False
        if kind == "power":
            return valid_power(payload)
        if kind == "status":
            return isinstance(payload.get("state"), str) and type(payload.get("estop_latched")) is bool
        if kind == "maintenance":
            required_ok = all(finite(payload.get(k)) for k in ("swept_area_pct", "model_cleanliness_pct", "reservoir_ml"))
            water_used = payload.get("water_used_ml")
            return required_ok and (water_used is None or finite(water_used))
        return True

    def dispatch(self, robot, action, command_id, run_context):
        suffix, qos = config.COMMANDS[action]
        topic = f"{robot['topicPrefix']}/{robot.get('commandTopics', {}).get(action, suffix).lstrip('/')}"
        content = {"command_id": command_id, **run_context}
        if action == "start":
            content.update(run_id=command_id, start_sector=0)
        if action == "stop":
            content["reason"] = "Operator emergency stop"
        if action == "reset":
            content["clear_reason"] = "Operator requested fault reset after inspection"
        with self.dispatch_lock:
            status = self.store.query("SELECT status FROM commands WHERE id=?", (command_id,))[0]["status"]
            if status != "Pending" or not self.ready.is_set():
                return False
            if action in {"pause", "resume"}:
                content["expires_at_ms"] = now_ms() + 10_000
            return self.publish_command(topic, content, qos)

    def publish_command(self, topic, content, qos):
        # A short-lived publisher never resends a command after a later reconnect.
        publisher = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, reconnect_on_failure=False)
        self.configure(publisher)
        publisher.connect_timeout = 2
        accepted = Event()

        def on_connect(client, userdata, flags, reason, properties):
            if not reason.is_failure:
                accepted.set()

        publisher.on_connect = on_connect
        try:
            publisher.connect(config.MQTT_HOST, config.MQTT_PORT, 10)
            deadline = monotonic() + 2
            while not accepted.is_set() and monotonic() < deadline:
                if publisher.loop(timeout=0.1) != mqtt.MQTT_ERR_SUCCESS:
                    return False
            if not accepted.is_set():
                return False
            message = publisher.publish(topic, json.dumps(content), qos=qos, retain=False)
            while not message.is_published() and monotonic() < deadline:
                if publisher.loop(timeout=0.1) != mqtt.MQTT_ERR_SUCCESS:
                    return False
            return message.is_published()
        except (OSError, ValueError, RuntimeError):
            log.warning("MQTT command delivery was not acknowledged on %s", topic)
            return False
        finally:
            publisher.disconnect()
