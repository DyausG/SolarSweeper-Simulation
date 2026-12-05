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
SIM2_OPTICAL_FAULT = 1 << 31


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
        pico: Any = None,
    ) -> None:
        self.socket_path = Path(socket_path)
        self.camera = camera
        self.env = env
        self.phys = phys
        self.fps = fps
        self.calibration_id = calibration_id
        self._lock = lock
        self.pico = pico

        self._srv_sock: socket.socket | None = None
        self._running = threading.Event()
        self._thread: threading.Thread | None = None
        self._clients: dict[socket.socket, memoryview | None] = {}
        self._clients_lock = threading.Lock()
        self.frame_id: int = 0
        self.latest_rgb: Any = None
        self.latest_frame_id: int = 0
        self.latest_capture_ns: int = 0

    def start(self) -> None:
        if self.socket_path.exists():
            self.socket_path.unlink()
        self.socket_path.parent.mkdir(parents=True, exist_ok=True)
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(str(self.socket_path))
        srv.listen(4)
        srv.settimeout(0.01)
        self._srv_sock = srv

        self._running.set()
        self._thread = threading.Thread(target=self._serve_loop, daemon=True, name="SimCameraSocketServer")
        self._thread.start()

    def _serve_loop(self) -> None:
        period = 1.0 / max(1.0, self.fps)
        next_frame = time.monotonic()
        t0_ns = time.monotonic_ns()

        # Warm up renderer (e.g. MuJoCo OpenGL/GLFW context) on this thread before clients connect
        with (self._lock if self._lock is not None else contextlib.nullcontext()):
            warm_env = self.env
            warm_phys = self.phys
        try:
            self.latest_rgb = self.camera.capture(warm_env, warm_phys)
            self.latest_frame_id = 0
            self.latest_capture_ns = time.monotonic_ns()
        except Exception:
            pass

        while self._running.is_set() and self._srv_sock is not None:
            try:
                cli, _ = self._srv_sock.accept()
                cli.setblocking(False)
                with self._clients_lock:
                    self._clients[cli] = None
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
                    from types import SimpleNamespace

                    ctx = self._lock if self._lock is not None else contextlib.nullcontext()
                    with ctx:
                        wet_mask = int(getattr(self.pico, "cmd_wet_mask", 0)) if self.pico is not None else 0
                        env_snap = SimpleNamespace(
                            NX=self.env.NX,
                            NY=self.env.NY,
                            CELL_MM=self.env.CELL_MM,
                            dust_grid=self.env.dust_grid.copy(),
                            stubborn_grid=self.env.stubborn_grid.copy(),
                            water_grid=self.env.water_grid.copy(),
                            visited_mask=self.env.visited_mask.copy(),
                            shadow_mask_type=self.env.shadow_mask_type,
                            glare_enabled=self.env.glare_enabled,
                            glare_intensity=self.env.glare_intensity,
                            glare_angle_deg=self.env.glare_angle_deg,
                            ambient_brightness=self.env.ambient_brightness,
                            lens_occlusion=self.env.lens_occlusion,
                            lens_blob_center_px=self.env.lens_blob_center_px,
                            lens_blob_radius_px=self.env.lens_blob_radius_px,
                        )
                        phys_snap = SimpleNamespace(
                            x_mm=self.phys.x_mm,
                            head_pivot_deg=self.phys.head_pivot_deg,
                            roller_angle_rad=self.phys.roller_angle_rad,
                            shaft_angle_rad=self.phys.shaft_angle_rad,
                        )
                    if isinstance(self.camera, SyntheticOverheadCamera):
                        rgb = self.camera.capture(env_snap, phys_snap, wet_mask=wet_mask)  # type: ignore[arg-type]
                    else:
                        rgb = self.camera.capture(env_snap, phys_snap)  # type: ignore[arg-type]
                    self.frame_id += 1
                    self.latest_rgb = rgb
                    self.latest_frame_id = self.frame_id
                    now_ns = time.monotonic_ns()
                    self.latest_capture_ns = now_ns
                    pkt = pack_sim2_frame(
                        rgb.tobytes(),
                        self.camera.WIDTH,
                        self.camera.HEIGHT,
                        self.frame_id,
                        now_ns - t0_ns,
                        now_ns,
                        self.calibration_id | (
                            SIM2_OPTICAL_FAULT if env_snap.glare_enabled or env_snap.lens_occlusion else 0
                        ),
                    )
                    with self._clients_lock:
                        for client in clients:
                            if self._clients[client] is None:
                                self._clients[client] = memoryview(pkt)
            self._flush_clients()

    def _flush_clients(self) -> None:
        # An idle daemon may leave the socket unread for a whole cycle.
        # Keep at most one frame in flight and finish it before sending another.
        with self._clients_lock:
            for client, pending in tuple(self._clients.items()):
                if pending is None:
                    continue
                try:
                    sent = client.send(pending)
                    self._clients[client] = pending[sent:] if sent < len(pending) else None
                except BlockingIOError:
                    continue
                except OSError:
                    del self._clients[client]
                    client.close()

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
