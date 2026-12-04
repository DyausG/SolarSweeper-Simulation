"""Autonomous Edge Daemon (Raspberry Pi 5 TinyFSM equivalent) communicating strictly
via COBS + CRC16 frames with PicoFirmwareSIL and publishing 10 Hz ss.hw.v1.ec01 telemetry.
"""
from __future__ import annotations

import json
import secrets
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

import numpy as np

from simulation.edge.camera_synth import SyntheticOverheadCamera
from simulation.edge.vision import SolarVisionPipeline, VisionReport
from simulation.sim.config import BaselineConfig, validate_telemetry_record
from simulation.sim.environment import SolarPanelEnvironment
from simulation.sim.pico_sil import (
    OP_ARM_PREPARE,
    OP_DISARM,
    OP_HELLO,
    OP_HOME,
    OP_KEEPALIVE,
    OP_MOVE_ABS,
    OP_ROLLER,
    OP_SESSION_BIND,
    OP_STATUS,
    OP_STOP,
    OP_WET_ZONES,
    PicoFirmwareSIL,
)
import protocol as wire_protocol  # noqa: E402


class VirtualSerialLink:
    """Protocol-compatible virtual USB CDC serial bridge with configurable CRC noise/drop."""

    def __init__(self, pico: PicoFirmwareSIL, seed: int = 123) -> None:
        self.pico = pico
        self.rng = np.random.default_rng(seed)
        self.packet_error_rate: float = 0.0
        self.disconnected: bool = False
        self.latency_ms: float = 0.0
        self.total_tx: int = 0
        self.corrupted_tx: int = 0
        self.retries: int = 0

    def exchange(self, frame: bytes, max_retries: int = 5) -> dict[str, Any] | None:
        """Send COBS frame across virtual USB CDC, handling simulated CRC corruption and retries."""
        if self.disconnected:
            return None

        for attempt in range(max_retries):
            self.total_tx += 1
            wire_bytes = frame
            if self.packet_error_rate > 0.0 and self.rng.random() < self.packet_error_rate:
                self.corrupted_tx += 1
                # Flip 1 bit inside payload/CRC before trailing delimiter
                corrupted = bytearray(frame)
                if len(corrupted) > 4:
                    corrupted[-4] ^= 0x04
                wire_bytes = bytes(corrupted)

            resp = self.pico.handle_frame(wire_bytes)
            if resp is not None:
                try:
                    return wire_protocol.decode(resp)
                except ValueError:
                    pass
            self.retries += 1
        return None


@dataclass
class DaemonMetrics:
    command_count: int = 0
    keepalive_count: int = 0
    telemetry_count: int = 0
    cached_telemetry_count: int = 0
    replayed_telemetry_count: int = 0
    schema_validation_errors: int = 0
    max_command_latency_ms: float = 0.0
    fault_detected_at_ms: int | None = None
    recovery_completed_at_ms: int | None = None
    passes_completed: int = 0


class EdgeDaemon:
    """Autonomous cleaning coordinator executing TinyFSM-style state transitions
    over binary COBS/CRC16 Pico commands and publishing MQTT telemetry.
    """

    def __init__(
        self,
        cfg: BaselineConfig,
        pico: PicoFirmwareSIL,
        camera: SyntheticOverheadCamera,
        vision: SolarVisionPipeline,
        env: SolarPanelEnvironment,
        telemetry_callback: Callable[[dict[str, Any]], None] | None = None,
        cache_path: Path | None = None,
        device_uid: str = "SS-BOT-01",
    ) -> None:
        self.cfg = cfg
        self.pico = pico
        self.serial = VirtualSerialLink(pico)
        self.camera = camera
        self.vision = vision
        self.env = env
        self.telemetry_callback = telemetry_callback
        self.cache_path = cache_path
        self.device_uid = device_uid

        self.fsm_state: str = "IDLE"
        self.boot_id: int = 0
        self.session_id: int = 0
        self.seq: int = 0
        self.network_outage: bool = False
        self.daemon_frozen_until_ms: int = -1
        self.remote_estop_requested: bool = False
        self.stop_confirmation: str = "NOT_REQUESTED"
        self._stop_terminal_fsm: str | None = None
        self._stop_observed_ms: int | None = None
        self._stop_observed_identity: tuple[int, int] | None = None
        self._stop_requested_ms: int = 0
        self._stop_acknowledged: bool = False
        self._last_stop_retry_ms: int = -1000

        self.last_vision: VisionReport | None = None
        self.last_camera_b64: str | None = None
        self.last_telemetry: dict[str, Any] | None = None
        self.telemetry_history: list[dict[str, Any]] = []
        self.offline_buffer: list[dict[str, Any]] = []
        self.metrics = DaemonMetrics()

        # Internal cycle execution queues
        self._last_keepalive_ms: int = -1000
        self._last_status_poll_ms: int = -1000
        self._wet_stations_queue: list[tuple[float, int]] = []
        self._current_wet_target: tuple[float, int] | None = None
        self._wet_subphase: str = "IDLE"
        self._wet_pulse_end_ms: int = 0
        self._dry_subphase: str = "IDLE"
        self._pass_index: int = 0
        self._max_passes: int = 2
        self._target_roller_rpm: int = 25
        self._target_speed_mm_s: float = cfg.speed_mm_s
        self._force_dry_only: bool = False
        self._wet_pulse_ms: int = 2500
        self._last_error_code: str | None = None

    def _next_seq(self) -> int:
        self.seq += 1
        return self.seq

    def _send_cmd(self, opcode: int, payload: dict[str, Any], lease_ms: int = 180) -> dict[str, Any] | None:
        t0 = time.perf_counter()
        seq = self._next_seq()
        frame = wire_protocol.encode(
            opcode,
            payload,
            boot=self.boot_id,
            session=self.session_id,
            seq=seq,
            lease=lease_ms,
            kind=0,
        )
        self.metrics.command_count += 1
        resp = self.serial.exchange(frame)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        if dt_ms > self.metrics.max_command_latency_ms:
            self.metrics.max_command_latency_ms = dt_ms
        return resp

    def start_job(
        self,
        roller_rpm: int = 25,
        speed_mm_s: float = 25.0,
        max_passes: int = 2,
        wet_pulse_ms: int = 2500,
        force_dry_only: bool = False,
    ) -> bool:
        """Initialize session, arm safety relay K1, and begin autonomous cycle."""
        self._target_roller_rpm = int(roller_rpm)
        self._target_speed_mm_s = float(speed_mm_s)
        self._max_passes = int(max_passes)
        self._wet_pulse_ms = int(wet_pulse_ms)
        self._force_dry_only = force_dry_only
        self._pass_index = 0
        self.remote_estop_requested = False
        self.stop_confirmation = "NOT_REQUESTED"
        self._stop_terminal_fsm = None
        self._stop_observed_ms = None
        self._stop_observed_identity = None
        self._stop_acknowledged = False

        if not self._bind_session():
            self.fsm_state = "ERROR"
            self._last_error_code = "SESSION_BIND_FAILED"
            return False

        # ARM_PREPARE + virtual reset edge
        arm_resp = self._send_cmd(OP_ARM_PREPARE, {}, lease_ms=200)
        if not self._matching_reply(arm_resp, OP_ARM_PREPARE):
            self._last_error_code = arm_resp["payload"].get("err", "ARM_FAIL") if arm_resp else "COMM_FAIL"
            self._request_disarm("ERROR", send_stop=True)
            return False

        self.pico.trigger_physical_reset_edge()

        home_resp = self._send_cmd(OP_HOME, {}, lease_ms=200)
        if not self._matching_reply(home_resp, OP_HOME):
            self._last_error_code = home_resp["payload"].get("err", "HOME_FAIL") if home_resp else "COMM_FAIL"
            self._request_disarm("ERROR", send_stop=True)
            return False

        self.fsm_state = "HOMING"
        self._last_keepalive_ms = self.pico.uptime_ms
        return True

    def _bind_session(self) -> bool:
        """Establish a fresh protocol identity without arming any outputs."""
        hello = wire_protocol.encode(OP_HELLO, {}, boot=0, session=0, seq=1, lease=0, kind=0)
        resp = self.serial.exchange(hello)
        if not resp or not resp["payload"].get("ok"):
            return False
        self.boot_id = int(resp["payload"]["boot"])

        self.session_id = secrets.randbits(63) | 1
        self.seq = 0
        bind_resp = self._send_cmd(OP_SESSION_BIND, {}, lease_ms=0)
        if not self._matching_reply(bind_resp, OP_SESSION_BIND):
            self.session_id = 0
            return False
        return True

    def request_stop(self, *, timeout: bool = False) -> None:
        if self._stop_terminal_fsm is not None:
            return
        if timeout:
            self._last_error_code = "SCENARIO_TIMEOUT"
        self._request_disarm("ERROR" if timeout else "STOPPED", send_stop=True)

    def trigger_remote_estop(self) -> None:
        """Request STOP/DISARM. Only matching wire STATUS can confirm outputs off."""
        if self.remote_estop_requested:
            return
        self.remote_estop_requested = True
        if self.session_id == 0:
            self._bind_session()
        self._request_disarm("EMERGENCY_STOP", send_stop=True)
        if self.metrics.fault_detected_at_ms is None:
            self.metrics.fault_detected_at_ms = self.pico.uptime_ms

    def _matching_reply(self, reply: dict[str, Any] | None, opcode: int) -> bool:
        return bool(reply and reply.get("kind") == 1 and reply.get("opcode") == opcode
                    and reply.get("boot") == self.boot_id and reply.get("session") == self.session_id
                    and reply.get("sequence") == self.seq and reply.get("payload", {}).get("ok") == 1)

    def _request_disarm(self, terminal_fsm: str, *, send_stop: bool = False) -> None:
        self._stop_terminal_fsm = terminal_fsm
        self.stop_confirmation = "REQUESTED"
        self._stop_observed_ms = None
        self._stop_observed_identity = None
        self._stop_requested_ms = self.pico.uptime_ms
        self.fsm_state = "EMERGENCY_STOP_PENDING" if terminal_fsm == "EMERGENCY_STOP" else "COMPLETING"
        if send_stop:
            self._send_cmd(OP_STOP, {}, lease_ms=0)
        reply = self._send_cmd(OP_DISARM, {}, lease_ms=0)
        self._stop_acknowledged = self._matching_reply(reply, OP_DISARM)
        self._last_stop_retry_ms = self.pico.uptime_ms

    def stop_status(self) -> dict[str, Any]:
        age = self.pico.uptime_ms - self._stop_observed_ms if self._stop_observed_ms is not None else None
        confirmed = self.stop_confirmation == "OUTPUTS_OFF_CONFIRMED" and age is not None and age <= 500
        evidence_identity = self._stop_observed_identity
        return {"requested": self._stop_terminal_fsm is not None,
                "request_acknowledged": self._stop_acknowledged,
                "outputs_confirmed": confirmed,
                "confirmation": "OUTPUTS_OFF_CONFIRMED" if confirmed else (
                    "REQUESTED" if self._stop_terminal_fsm else "NOT_REQUESTED"),
                "source": "validated_serial_status" if confirmed else "unconfirmed",
                "observed_at_ms": self._stop_observed_ms, "observation_age_ms": age,
                "observation_identity": ({"boot_id": str(evidence_identity[0]), "session_id": str(evidence_identity[1])}
                                         if evidence_identity is not None else None),
                "physical_rest_confirmed": False}

    def _poll_paginated_telemetry(self) -> dict[str, Any] | None:
        """Read STATUS pages 0..3, verify matching sample_id, and build ss.hw.v1.ec01 record."""
        pages: list[dict[str, Any]] = []
        stop_evidence_valid = True
        for pg in range(4):
            resp = self._send_cmd(OP_STATUS, {"page": pg}, lease_ms=0)
            if not resp or not resp["payload"].get("ok"):
                return None
            pages.append(resp["payload"])
            stop_evidence_valid &= self._matching_reply(resp, OP_STATUS) and resp["payload"].get("pg") == pg

        sample_ids = {p.get("id") for p in pages}
        if len(sample_ids) != 1:
            return None  # Reject partial/mismatched page merge per EC01 contract

        p0, p1, p2, p3 = pages
        up = p0.get("up")
        stop_evidence_fresh = (isinstance(up, int) and not isinstance(up, bool)
                               and self._stop_requested_ms <= up <= self.pico.uptime_ms
                               and self.pico.uptime_ms - up <= 100)
        if (self._stop_terminal_fsm is not None and stop_evidence_valid and stop_evidence_fresh
                and len({p.get("up") for p in pages}) == 1
                and isinstance(p0.get("id"), int) and not isinstance(p0.get("id"), bool)):
            # Additional page-2 command bits are the minimal P0-A observation
            # needed here. Full telemetry/schema repair remains P1-A.
            off = (p0.get("st") in ("DISARMED", "FAULT") and p0.get("ref") == 0
                   and p1.get("k1") == 0 and p2.get("wm") == 0
                   and p2.get("en") == 0 and p2.get("rc") == 0)
            self.stop_confirmation = "OUTPUTS_OFF_CONFIRMED" if off else "REQUESTED"
            self._stop_observed_ms = self.pico.uptime_ms
            # These identities were checked against every STATUS reply above.
            self._stop_observed_identity = (self.boot_id, self.session_id)
        faults_list = sorted(self.pico.latched_faults.keys())
        pos_source = "drive_shaft" if p0["ref"] == 1 else "unreferenced"

        record: dict[str, Any] = {
            "schema_version": "ss.hw.v1.ec01",
            "device_uid": self.device_uid,
            "boot_id": self.boot_id,
            "session_id": self.session_id,
            "sample_id": int(p0["id"]),
            "host_received_ns": time.time_ns(),
            "synthetic": True,
            "configuration_hash": self.pico.config_hash,
            "firmware_hash": self.pico.firmware_hash,
            "position_source": pos_source,
            "reference_valid": bool(p0["ref"]),
            "x_estimated_um": int(p0["x"]),
            "x_actual_um": None,  # Null unless independent linear encoder installed per EC01 contract
            "x_left_independent_um": None,
            "x_right_independent_um": None,
            "state": str(p0["st"]),
            "chain_ok": bool(p1["ch"]),
            "k1_coil_energized": bool(p1["k1"]),
            "watchdog_health": bool(p1["wd"]),
            "home_left": bool(p1["hl"]),
            "home_right": bool(p1["hr"]),
            "battery_protected_mV": int(p3["bp"]),
            "battery_terminal_mV": int(p3["bv"]),
            "raw_mV": int(p3["bp"]) - 10,
            "rail5_mV": int(p3["r5"]),
            "rail12ctrl_mV": 12010,
            "rail12act_mV": int(p2["ra"]),
            "battery_mA": int(p3["bi"]),
            "water_ok": bool(p3["wk"]),
            "leak": int(p3["lk"]) > 1000,
            "applied_wet_mask": int(p2["wm"]),
            "applied_roller_rpm": int(p2["rpm"]),
            "faults": faults_list,
        }

        val_errs = validate_telemetry_record(record, self.cfg.telemetry_schema, enforce_commissioning_zero_actuators=False)
        if val_errs:
            self.metrics.schema_validation_errors += len(val_errs)

        self.last_telemetry = record
        self.telemetry_history.append(record)
        self.metrics.telemetry_count += 1

        # Publish via MQTT or disk-backed offline buffer
        if self.network_outage:
            self.offline_buffer.append(record)
            self.metrics.cached_telemetry_count += 1
            if self.cache_path is not None:
                with self.cache_path.open("a", encoding="utf-8") as f:
                    f.write(json.dumps(record) + "\n")
        else:
            if self.offline_buffer:
                for cached in self.offline_buffer:
                    if self.telemetry_callback is not None:
                        self.telemetry_callback(cached)
                    self.metrics.replayed_telemetry_count += 1
                self.offline_buffer.clear()
                if self.cache_path is not None and self.cache_path.exists():
                    self.cache_path.unlink(missing_ok=True)
            if self.telemetry_callback is not None:
                self.telemetry_callback(record)
        return record

    def _run_vision_inspection(self) -> None:
        rgb = self.camera.capture(self.env, self.pico.phys)
        self.last_camera_b64 = self.camera.frame_to_base64_png(rgb)
        self.last_vision = self.vision.inspect(rgb, self.pico.phys.x_mm, self.pico.uptime_ms)

    def step(self) -> None:
        """Execute one edge daemon tick (keepalives, 10 Hz telemetry, FSM planning)."""
        now_ms = self.pico.uptime_ms

        # Simulate frozen daemon if injected (SCN-E02)
        if now_ms < self.daemon_frozen_until_ms:
            return

        # 10 Hz telemetry polling
        if self.session_id != 0 and (now_ms - self._last_status_poll_ms) >= 100:
            self._last_status_poll_ms = now_ms
            self._poll_paginated_telemetry()

        if self._stop_terminal_fsm is not None:
            if self.stop_status()["outputs_confirmed"]:
                self.fsm_state = self._stop_terminal_fsm
            else:
                self.fsm_state = ("EMERGENCY_STOP_PENDING" if self._stop_terminal_fsm == "EMERGENCY_STOP"
                                  else "COMPLETING")
                if now_ms - self._last_stop_retry_ms >= 100:
                    if self.session_id == 0:
                        self._bind_session()
                    reply = self._send_cmd(OP_DISARM, {}, lease_ms=0)
                    self._stop_acknowledged |= self._matching_reply(reply, OP_DISARM)
                    self._last_stop_retry_ms = now_ms
            return  # Never renew a lease or advance a job after a stop request.

        # Check for Pico hardware fault or reset
        if self.pico.state == "FAULT" and self.fsm_state not in ("ERROR", "EMERGENCY_STOP", "IDLE"):
            self.fsm_state = "ERROR"
            if self.metrics.fault_detected_at_ms is None:
                self.metrics.fault_detected_at_ms = now_ms
            return

        if self.pico.state == "DISARMED" and self.fsm_state not in ("IDLE", "COMPLETED", "ERROR", "EMERGENCY_STOP"):
            # Watchdog or unexpected reboot detected
            self.fsm_state = "ERROR"
            if self.metrics.fault_detected_at_ms is None:
                self.metrics.fault_detected_at_ms = now_ms
            return

        # 50 ms KEEPALIVE renewal whenever active
        if self.fsm_state in ("HOMING", "WET_CLEANING", "DRY_CLEANING", "PARKING"):
            if (now_ms - self._last_keepalive_ms) >= 50:
                self._last_keepalive_ms = now_ms
                self._send_cmd(OP_KEEPALIVE, {}, lease_ms=180)
                self.metrics.keepalive_count += 1

        # FSM transitions
        if self.fsm_state == "HOMING":
            if self.pico.state == "READY_HOMED":
                self.fsm_state = "INSPECTION"

        elif self.fsm_state == "INSPECTION":
            self._run_vision_inspection()
            assert self.last_vision is not None
            rep = self.last_vision
            if rep.abstain or (rep.recommended_action == "ABSTAIN_CLEAN" and self._pass_index == 0):
                self.fsm_state = "PARKING"
            elif rep.recommended_action == "WET_AND_DRY_CLEAN" and not self._force_dry_only and not self.pico.commissioning_mode:
                self._wet_stations_queue = list(rep.wet_dose_stations_mm)
                self._current_wet_target = None
                self._wet_subphase = "NEXT_STATION"
                self.fsm_state = "WET_CLEANING"
            else:
                self._dry_subphase = "START_PASS"
                self.fsm_state = "DRY_CLEANING"

        elif self.fsm_state == "WET_CLEANING":
            self._step_wet_cleaning(now_ms)

        elif self.fsm_state == "DRY_CLEANING":
            self._step_dry_cleaning(now_ms)

        elif self.fsm_state == "REINSPECTION":
            self._run_vision_inspection()
            assert self.last_vision is not None
            rep = self.last_vision
            can_wet = self.pico.hw.water_ok and not self._force_dry_only and not self.pico.commissioning_mode
            need_more = (not rep.abstain and self._pass_index < self._max_passes
                         and (rep.estimated_dust_level > 0.14 or (can_wet and bool(rep.wet_dose_stations_mm))))
            if need_more:
                if rep.wet_dose_stations_mm and can_wet:
                    self._wet_stations_queue = list(rep.wet_dose_stations_mm)
                    self._current_wet_target = None
                    self._wet_subphase = "NEXT_STATION"
                    self.fsm_state = "WET_CLEANING"
                else:
                    self._dry_subphase = "START_PASS"
                    self.fsm_state = "DRY_CLEANING"
            else:
                self.fsm_state = "PARKING"

        elif self.fsm_state == "PARKING":
            if self.pico.phys.x_mm > 1.0 and self.pico.state == "READY_HOMED":
                self._move(0)
            elif self.pico.state == "READY_HOMED" and self.pico.phys.x_mm <= 1.0:
                self._request_disarm("COMPLETED")
                self._poll_paginated_telemetry()

    def _move(self, target_um: int) -> bool:
        reply = self._send_cmd(
            OP_MOVE_ABS,
            {"x_um": target_um, "v_um_s": int(round(self._target_speed_mm_s * 1000)), "a_um_s2": 100000},
            lease_ms=180,
        )
        if self._matching_reply(reply, OP_MOVE_ABS):
            return True
        self._last_error_code = reply["payload"].get("err", "MOVE_UNCONFIRMED") if reply else "MOVE_UNCONFIRMED"
        self._request_disarm("ERROR", send_stop=True)
        return False

    def _step_wet_cleaning(self, now_ms: int) -> None:
        if self._wet_subphase == "NEXT_STATION":
            if not self._wet_stations_queue or not self.pico.hw.water_ok:
                self._dry_subphase = "START_PASS"
                self.fsm_state = "DRY_CLEANING"
                return
            self._current_wet_target = self._wet_stations_queue.pop(0)
            target_x_um = int(round(self._current_wet_target[0] * 1000.0))
            if self._move(target_x_um):
                self._wet_subphase = "WAIT_ARRIVE"

        elif self._wet_subphase == "WAIT_ARRIVE":
            if self.pico.state == "READY_HOMED":
                assert self._current_wet_target is not None
                _, z_mask = self._current_wet_target
                resp = self._send_cmd(
                    OP_WET_ZONES,
                    {"mask": z_mask, "ms": self._wet_pulse_ms, "cal": 1},
                    lease_ms=180,
                )
                if not self._matching_reply(resp, OP_WET_ZONES):
                    # The qualified low-water case can continue dry. An
                    # unacknowledged wet command has an unknown applied state.
                    if self.pico.hw.water_ok:
                        self._last_error_code = resp["payload"].get("err", "DOSE_UNCONFIRMED") if resp else "DOSE_UNCONFIRMED"
                        self._request_disarm("ERROR", send_stop=True)
                        return
                    self._dry_subphase = "START_PASS"
                    self.fsm_state = "DRY_CLEANING"
                    return
                self._wet_pulse_end_ms = now_ms + self._wet_pulse_ms + 80
                self._wet_subphase = "WAIT_PULSE"

        elif self._wet_subphase == "WAIT_PULSE":
            if now_ms >= self._wet_pulse_end_ms and self.pico.cmd_wet_mask == 0:
                self._wet_subphase = "NEXT_STATION"

    def _step_dry_cleaning(self, now_ms: int) -> None:
        if self._dry_subphase == "START_PASS":
            if not self.pico.commissioning_mode and not self.pico.phys.head_lifted:
                self._send_cmd(
                    OP_ROLLER,
                    {"rpm": self._target_roller_rpm, "max_ms": 10000},
                    lease_ms=180,
                )
            if self._move(round(self.cfg.travel_mm * 1000)):
                self._dry_subphase = "TRAVERSE_OUT"

        elif self._dry_subphase == "TRAVERSE_OUT":
            # Re-arm roller timer before 10s deadline expires during 48s full stroke
            if self.pico.cmd_roller_rpm == 0 and not self.pico.commissioning_mode and not self.pico.phys.head_lifted:
                if self.pico.state == "MOVING":
                    self._send_cmd(OP_ROLLER, {"rpm": self._target_roller_rpm, "max_ms": 10000}, lease_ms=180)
            if self.pico.state == "READY_HOMED" and self._move(0):
                self._dry_subphase = "TRAVERSE_BACK"

        elif self._dry_subphase == "TRAVERSE_BACK":
            if self.pico.cmd_roller_rpm == 0 and not self.pico.commissioning_mode and not self.pico.phys.head_lifted:
                if self.pico.state == "MOVING":
                    self._send_cmd(OP_ROLLER, {"rpm": self._target_roller_rpm, "max_ms": 10000}, lease_ms=180)
            if self.pico.state == "READY_HOMED":
                if not self.pico.commissioning_mode:
                    self._send_cmd(OP_ROLLER, {"rpm": 0, "max_ms": 0}, lease_ms=180)
                self._pass_index += 1
                self.metrics.passes_completed += 1
                self.fsm_state = "REINSPECTION"
