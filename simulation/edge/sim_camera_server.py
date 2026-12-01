"""SIM2 Unix domain socket server streaming SyntheticOverheadCamera RGB24 frames."""
from __future__ import annotations

import contextlib
import socket
import struct
import threading
import time
from pathlib import Path

from simulation.edge.camera_synth import SyntheticOverheadCamera
from simulation.sim.environment import SolarPanelEnvironment
from simulation.sim.physics_3d import GantryPhysics3D

SIM2_MAGIC = 0x53494D32
SIM2_HEADER = struct.Struct("<IIIQQQII")  # 44 bytes LE


def pack_sim2_frame(
    rgb_bytes: bytes,
    width: int,
    height: int,
    frame_id: int,
    sim_time_ns: int,
    capture_monotonic_ns: int | None = None,
    calibration_id: int = 1,
) -> bytes:
    if capture_monotonic_ns is None:
        capture_monotonic_ns = time.monotonic_ns()
    hdr = SIM2_HEADER.pack(
        SIM2_MAGIC,
        width,
        height,
        frame_id,
        sim_time_ns,
        capture_monotonic_ns,
        calibration_id,
        len(rgb_bytes),
    )
    return hdr + rgb_bytes


class SimCameraSocketServer:
    def __init__(
        self,
        socket_path: str | Path,
        camera: SyntheticOverheadCamera,
        env: SolarPanelEnvironment,
        phys: GantryPhysics3D,
        fps: float = 10.0,
        calibration_id: int = 1,
        lock: threading.Lock | None = None,
    ) -> None:
        self.socket_path = Path(socket_path)
        self.camera = camera
        self.env = env
        self.phys = phys
        self.fps = fps
        self.calibration_id = calibration_id
        self._lock = lock

        self._srv_sock: socket.socket | None = None
        self._running = threading.Event()
        self._thread: threading.Thread | None = None
        self._clients: list[socket.socket] = []
        self._clients_lock = threading.Lock()
        self.frame_id: int = 0

    def start(self) -> None:
        if self.socket_path.exists():
            self.socket_path.unlink()
        self.socket_path.parent.mkdir(parents=True, exist_ok=True)
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(str(self.socket_path))
        srv.listen(4)
        srv.settimeout(0.1)
        self._srv_sock = srv

        self._running.set()
        self._thread = threading.Thread(target=self._serve_loop, daemon=True, name="SimCameraSocketServer")
        self._thread.start()

    def _serve_loop(self) -> None:
        period = 1.0 / max(1.0, self.fps)
        next_frame = time.monotonic()
        t0_ns = time.monotonic_ns()

        while self._running.is_set() and self._srv_sock is not None:
            try:
                cli, _ = self._srv_sock.accept()
                cli.setblocking(True)
                with self._clients_lock:
                    self._clients.append(cli)
            except socket.timeout:
                pass
            except OSError:
                break

            now = time.monotonic()
            if now >= next_frame:
                next_frame = now + period
                with self._clients_lock:
                    clients = list(self._clients)
                if clients:
                    ctx = self._lock if self._lock is not None else contextlib.nullcontext()
                    with ctx:
                        rgb = self.camera.capture(self.env, self.phys)
                    self.frame_id += 1
                    now_ns = time.monotonic_ns()
                    pkt = pack_sim2_frame(
                        rgb.tobytes(),
                        self.camera.WIDTH,
                        self.camera.HEIGHT,
                        self.frame_id,
                        now_ns - t0_ns,
                        now_ns,
                        self.calibration_id,
                    )
                    dead: list[socket.socket] = []
                    for c in clients:
                        try:
                            c.sendall(pkt)
                        except OSError:
                            dead.append(c)
                    if dead:
                        with self._clients_lock:
                            for d in dead:
                                if d in self._clients:
                                    self._clients.remove(d)
                                try:
                                    d.close()
                                except OSError:
                                    pass

    def stop(self) -> None:
        self._running.clear()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
        with self._clients_lock:
            for c in self._clients:
                try:
                    c.close()
                except OSError:
                    pass
            self._clients.clear()
        if self._srv_sock is not None:
            try:
                self._srv_sock.close()
            except OSError:
                pass
            self._srv_sock = None
        if self.socket_path.exists():
            try:
                self.socket_path.unlink()
            except OSError:
                pass
