"""Fleet-scale MQTT + SQLite WAL stress benchmark (5-50 concurrent producers at 10 Hz)."""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
import threading
import time
from pathlib import Path

import paho.mqtt.client as mqtt

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from simulation.cloud.broker_backend import TelemetryRepository
from simulation.cloud.mqtt_gateway import MqttGateway
from simulation.cloud.mqtt_test_broker import ManagedMqttBroker


def _pct(vals: list[float], p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    idx = (p / 100.0) * (len(s) - 1)
    lo = int(idx)
    hi = min(lo + 1, len(s) - 1)
    frac = idx - lo
    return s[lo] * (1.0 - frac) + s[hi] * frac


def main() -> int:
    parser = argparse.ArgumentParser(description="MQTT fleet stress benchmark")
    parser.add_argument("--nodes", type=int, default=50)
    parser.add_argument("--rate-hz", type=float, default=10.0)
    parser.add_argument("--duration-s", type=float, default=5.0)
    args = parser.parse_args()

    broker = ManagedMqttBroker()
    port = broker.start()
    db_file = Path(tempfile.gettempdir()) / f"bench_fleet_stress_{int(time.time())}.sqlite"
    repo = TelemetryRepository(db_file)
    gw = MqttGateway(repo, broker_host="127.0.0.1", broker_port=port)
    gw.start()

    sent_count = 0
    sent_lock = threading.Lock()
    ingest_lat_ms: list[float] = []
    lat_lock = threading.Lock()

    orig_insert = repo.insert_daemon_telemetry

    def timed_insert(device_uid: str, topic: str, payload: dict) -> bool:
        t0 = time.perf_counter()
        ok = orig_insert(device_uid, topic, payload)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        with lat_lock:
            ingest_lat_ms.append(dt_ms)
        return ok

    repo.insert_daemon_telemetry = timed_insert  # type: ignore[method-assign]

    stop_ev = threading.Event()

    def producer(node_idx: int) -> None:
        nonlocal sent_count
        dev_id = f"SS-BOT-{node_idx:03d}"
        if hasattr(mqtt, "CallbackAPIVersion"):
            cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"prod-{dev_id}")
        else:
            cli = mqtt.Client(client_id=f"prod-{dev_id}")
        cli.connect("127.0.0.1", port, keepalive=30)
        cli.loop_start()
        period = 1.0 / max(1.0, args.rate_hz)
        seq = 0
        try:
            while not stop_ev.is_set():
                seq += 1
                payload = json.dumps({
                    "device_id": dev_id,
                    "message_id": f"{dev_id}-{seq}",
                    "state": "Idle",
                    "current_sector": 0,
                    "ts_ns": time.monotonic_ns(),
                })
                info = cli.publish(f"solarsweeper/{dev_id}/telemetry/status", payload, qos=1)
                info.wait_for_publish(timeout=2.0)
                with sent_lock:
                    sent_count += 1
                time.sleep(period)
        finally:
            cli.loop_stop()
            cli.disconnect()

    threads = [threading.Thread(target=producer, args=(i,), daemon=True) for i in range(args.nodes)]
    for t in threads:
        t.start()
    time.sleep(args.duration_s)
    stop_ev.set()
    for t in threads:
        t.join(timeout=3.0)
    time.sleep(0.5)

    gw.stop()
    broker.stop()
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(db_file) + suffix)
        p.unlink(missing_ok=True)

    loss_pct = 0.0 if sent_count == 0 else max(0.0, (sent_count - gw.messages_received) / sent_count * 100.0)
    report = {
        "nodes": args.nodes,
        "rate_hz": args.rate_hz,
        "duration_s": args.duration_s,
        "sent_messages": sent_count,
        "received_messages": gw.messages_received,
        "loss_pct": round(loss_pct, 3),
        "sqlite_ingest_latency_ms": {
            "p50": round(_pct(ingest_lat_ms, 50), 3),
            "p95": round(_pct(ingest_lat_ms, 95), 3),
            "p99": round(_pct(ingest_lat_ms, 99), 3),
        },
        "mqtt_backend": broker.backend_kind,
    }
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
