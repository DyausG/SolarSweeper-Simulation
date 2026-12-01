"""Managed MQTT broker for integration tests & benchmarks.

Uses local `mosquitto` if installed, otherwise falls back to a lightweight
pure-Python MQTT 3.1.1 broker supporting QoS 0/1/2, wildcard subscriptions,
and non-retained command delivery.
"""
from __future__ import annotations

import shutil
import socket
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Any


def _encode_rem_len(n: int) -> bytes:
    out = bytearray()
    while True:
        b = n % 128
        n //= 128
        if n > 0:
            b |= 0x80
        out.append(b)
        if n == 0:
            break
    return bytes(out)


def _read_exact(sock: socket.socket, n: int) -> bytes:
    buf = bytearray()
    while len(buf) < n:
        chunk = sock.recv(n - len(buf))
        if not chunk:
            raise EOFError("EOF")
        buf.extend(chunk)
    return bytes(buf)


def _read_rem_len(sock: socket.socket) -> int:
    mult = 1
    val = 0
    for _ in range(4):
        b = _read_exact(sock, 1)[0]
        val += (b & 0x7F) * mult
        if (b & 0x80) == 0:
            return val
        mult *= 128
    raise ValueError("Malformed remaining length")


def _topic_matches(sub: str, topic: str) -> bool:
    sp = sub.split("/")
    tp = topic.split("/")
    for i, s in enumerate(sp):
        if s == "#":
            return True
        if i >= len(tp):
            return False
        if s != "+" and s != tp[i]:
            return False
    return len(sp) == len(tp)


class EmbeddedMqttBroker:
    def __init__(self, host: str = "127.0.0.1", port: int = 0) -> None:
        self.host = host
        self.port = port
        self._srv: socket.socket | None = None
        self._running = threading.Event()
        self._thread: threading.Thread | None = None
        self._clients_lock = threading.Lock()
        self._subs: dict[socket.socket, list[str]] = {}
        self._send_locks: dict[socket.socket, threading.Lock] = {}
        self._msg_id = 0

    def start(self) -> int:
        srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        srv.bind((self.host, self.port))
        srv.listen(128)
        srv.settimeout(0.2)
        self._srv = srv
        self.port = int(srv.getsockname()[1])
        self._running.set()
        self._thread = threading.Thread(target=self._accept_loop, daemon=True, name="EmbeddedMqttBroker")
        self._thread.start()
        return self.port

    def _send(self, cli: socket.socket, data: bytes) -> None:
        with self._clients_lock:
            lk = self._send_locks.get(cli)
        if lk is None:
            return
        with lk:
            cli.sendall(data)

    def _accept_loop(self) -> None:
        while self._running.is_set() and self._srv is not None:
            try:
                cli, _ = self._srv.accept()
                cli.settimeout(None)
                with self._clients_lock:
                    self._subs[cli] = []
                    self._send_locks[cli] = threading.Lock()
                t = threading.Thread(target=self._client_loop, args=(cli,), daemon=True)
                t.start()
            except socket.timeout:
                continue
            except OSError:
                break

    def _client_loop(self, cli: socket.socket) -> None:
        try:
            while self._running.is_set():
                hdr = cli.recv(1)
                if not hdr:
                    break
                b0 = hdr[0]
                ptype = (b0 >> 4) & 0x0F
                qos = (b0 >> 1) & 0x03
                rem_len = _read_rem_len(cli)
                body = _read_exact(cli, rem_len) if rem_len > 0 else b""

                if ptype == 1:  # CONNECT
                    self._send(cli, b"\x20\x02\x00\x00")
                elif ptype == 3:  # PUBLISH
                    tlen = int.from_bytes(body[0:2], "big")
                    topic = body[2 : 2 + tlen].decode("utf-8", errors="replace")
                    off = 2 + tlen
                    pkt_id = 0
                    if qos > 0:
                        pkt_id = int.from_bytes(body[off : off + 2], "big")
                        off += 2
                    payload = body[off:]
                    if qos == 1:
                        self._send(cli, b"\x40\x02" + pkt_id.to_bytes(2, "big"))
                    elif qos == 2:
                        self._send(cli, b"\x50\x02" + pkt_id.to_bytes(2, "big"))
                    self._fanout(topic, payload)
                elif ptype == 6:  # PUBREL
                    pkt_id = int.from_bytes(body[0:2], "big")
                    self._send(cli, b"\x70\x02" + pkt_id.to_bytes(2, "big"))
                elif ptype == 8:  # SUBSCRIBE
                    pkt_id = int.from_bytes(body[0:2], "big")
                    off = 2
                    granted = bytearray()
                    new_subs: list[str] = []
                    while off < len(body):
                        slen = int.from_bytes(body[off : off + 2], "big")
                        off += 2
                        filt = body[off : off + slen].decode("utf-8", errors="replace")
                        off += slen
                        req_qos = body[off] & 0x03
                        off += 1
                        new_subs.append(filt)
                        granted.append(req_qos)
                    with self._clients_lock:
                        if cli in self._subs:
                            self._subs[cli].extend(new_subs)
                    suback_body = pkt_id.to_bytes(2, "big") + bytes(granted)
                    self._send(cli, b"\x90" + _encode_rem_len(len(suback_body)) + suback_body)
                elif ptype == 10:  # UNSUBSCRIBE
                    pkt_id = int.from_bytes(body[0:2], "big")
                    self._send(cli, b"\xB0\x02" + pkt_id.to_bytes(2, "big"))
                elif ptype == 12:  # PINGREQ
                    self._send(cli, b"\xD0\x00")
                elif ptype == 14:  # DISCONNECT
                    break
        except Exception:
            pass
        finally:
            with self._clients_lock:
                self._subs.pop(cli, None)
                self._send_locks.pop(cli, None)
            try:
                cli.close()
            except OSError:
                pass

    def _fanout(self, topic: str, payload: bytes) -> None:
        with self._clients_lock:
            targets = [
                cli
                for cli, filts in self._subs.items()
                if any(_topic_matches(f, topic) for f in filts)
            ]
        tbytes = topic.encode("utf-8")
        pkt_body = len(tbytes).to_bytes(2, "big") + tbytes + payload
        pkt = b"\x30" + _encode_rem_len(len(pkt_body)) + pkt_body
        for cli in targets:
            try:
                self._send(cli, pkt)
            except Exception:
                pass

    def stop(self) -> None:
        self._running.clear()
        if self._srv is not None:
            try:
                self._srv.close()
            except OSError:
                pass
            self._srv = None
        with self._clients_lock:
            clients = list(self._subs.keys())
            self._subs.clear()
            self._send_locks.clear()
        for c in clients:
            try:
                c.close()
            except OSError:
                pass
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None


class ManagedMqttBroker:
    def __init__(self, port: int = 0) -> None:
        self.requested_port = port
        self.port: int = 0
        self.backend_kind: str = "embedded"
        self._proc: subprocess.Popen[bytes] | None = None
        self._cfg_file: Path | None = None
        self._embedded: EmbeddedMqttBroker | None = None

    def start(self) -> int:
        mosq = shutil.which("mosquitto")
        if mosq is not None:
            port = self.requested_port
            if port == 0:
                s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
                s.bind(("127.0.0.1", 0))
                port = int(s.getsockname()[1])
                s.close()
            fd, cfg_p = tempfile.mkstemp(prefix="mosq_", suffix=".conf")
            self._cfg_file = Path(cfg_p)
            with open(fd, "w", encoding="utf-8") as f:
                f.write(f"listener {port} 127.0.0.1\nallow_anonymous true\npersistence false\n")
            self._proc = subprocess.Popen(
                [mosq, "-c", str(self._cfg_file)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            deadline = time.monotonic() + 3.0
            while time.monotonic() < deadline:
                try:
                    with socket.create_connection(("127.0.0.1", port), timeout=0.2):
                        self.port = port
                        self.backend_kind = "mosquitto"
                        return port
                except OSError:
                    time.sleep(0.05)
            self.stop()

        self._embedded = EmbeddedMqttBroker(port=self.requested_port)
        self.port = self._embedded.start()
        self.backend_kind = "embedded"
        return self.port

    def stop(self) -> None:
        if self._proc is not None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=2.0)
            except subprocess.TimeoutExpired:
                self._proc.kill()
            self._proc = None
        if self._cfg_file is not None:
            self._cfg_file.unlink(missing_ok=True)
            self._cfg_file = None
        if self._embedded is not None:
            self._embedded.stop()
            self._embedded = None
