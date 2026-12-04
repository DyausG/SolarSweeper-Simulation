"""Thin raw PTY bridge between C++ PicoCobsHardwareDriver and PicoFirmwareSIL.

Forwards 0x00-delimited COBS/CRC16 frames directly between a POSIX PTY and
PicoFirmwareSIL.handle_frame(), while stepping GantryPhysics3D + HardwarePlant
independently at 20 ms ticks (preserving P0-A settling even if the daemon hangs).
"""
from __future__ import annotations

import contextlib
import os
import select
import threading
import time
from pathlib import Path

from simulation.sim.pico_sil import PicoFirmwareSIL


class SimPicoPtyBridge:
    def __init__(
        self,
        pico: PicoFirmwareSIL,
        symlink_path: str | Path | None = None,
        dt_s: float = 0.02,
        auto_reset_edge: bool = True,
        lock: threading.Lock | None = None,
    ) -> None:
        self.pico = pico
        self.pico.forbid_wet_while_moving = True
        self.symlink_path = Path(symlink_path) if symlink_path else None
        self.dt_s = dt_s
        self.auto_reset_edge = auto_reset_edge
        self._lock = lock

        self.master_fd: int = -1
        self.slave_fd: int = -1
        self.slave_path: str = ""

        self._running = threading.Event()
        self._thread: threading.Thread | None = None
        self._rx_buf = bytearray()
        self.frames_rx: int = 0
        self.frames_tx: int = 0

    def start(self) -> str:
        if os.name != "posix":
            raise RuntimeError("The virtual Pico PTY requires a POSIX host.")
        import pty
        import tty

        master_fd, slave_fd = pty.openpty()
        tty.setraw(master_fd)
        tty.setraw(slave_fd)
        os.set_blocking(master_fd, False)

        self.master_fd = master_fd
        self.slave_fd = slave_fd
        self.slave_path = os.ttyname(slave_fd)

        if self.symlink_path is not None:
            if self.symlink_path.exists() or self.symlink_path.is_symlink():
                self.symlink_path.unlink()
            self.symlink_path.parent.mkdir(parents=True, exist_ok=True)
            os.symlink(self.slave_path, self.symlink_path)

        self._running.set()
        self._thread = threading.Thread(target=self._loop, daemon=True, name="SimPicoPtyBridge")
        self._thread.start()
        return str(self.symlink_path) if self.symlink_path else self.slave_path

    def _write_all(self, data: bytes) -> None:
        view = memoryview(data)
        offset = 0
        while offset < len(view) and self._running.is_set():
            try:
                n = os.write(self.master_fd, view[offset:])
                if n > 0:
                    offset += n
            except BlockingIOError:
                select.select([], [self.master_fd], [], 0.01)
            except OSError:
                break

    def _drain_rx_and_handle(self) -> None:
        while True:
            try:
                chunk = os.read(self.master_fd, 4096)
                if not chunk:
                    break
                self._rx_buf.extend(chunk)
            except BlockingIOError:
                break
            except OSError:
                break

        while True:
            idx = self._rx_buf.find(b"\x00")
            if idx < 0:
                break
            frame = bytes(self._rx_buf[: idx + 1])
            del self._rx_buf[: idx + 1]
            self.frames_rx += 1
            ctx = self._lock if self._lock is not None else contextlib.nullcontext()
            with ctx:
                resp = self.pico.handle_frame(frame)
                ev_frames = list(self.pico.event_queue)
                self.pico.event_queue.clear()
            if resp is not None:
                self._write_all(resp)
                self.frames_tx += 1
            for ev_frame in ev_frames:
                self._write_all(ev_frame)
                self.frames_tx += 1

    def _loop(self) -> None:
        next_step = time.monotonic()
        while self._running.is_set():
            now = time.monotonic()
            timeout = max(0.001, min(0.005, next_step - now))
            try:
                rlist, _, _ = select.select([self.master_fd], [], [], timeout)
            except (OSError, ValueError):
                break

            if rlist:
                self._drain_rx_and_handle()

            now = time.monotonic()
            if now >= next_step:
                self._drain_rx_and_handle()
                ctx = self._lock if self._lock is not None else contextlib.nullcontext()
                with ctx:
                    self.pico.step(self.dt_s)
                    if self.auto_reset_edge and self.pico.state == "RESET_PENDING":
                        self.pico.trigger_physical_reset_edge()
                    ev_frames = list(self.pico.event_queue)
                    self.pico.event_queue.clear()
                for ev_frame in ev_frames:
                    self._write_all(ev_frame)
                    self.frames_tx += 1
                next_step += self.dt_s
                if now - next_step > 0.04:
                    next_step = now + self.dt_s

    def stop(self) -> None:
        self._running.clear()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
            self._thread = None
        for fd_attr in ("master_fd", "slave_fd"):
            fd = getattr(self, fd_attr)
            if fd >= 0:
                try:
                    os.close(fd)
                except OSError:
                    pass
                setattr(self, fd_attr, -1)
        if self.symlink_path is not None and self.symlink_path.is_symlink():
            try:
                self.symlink_path.unlink()
            except OSError:
                pass
