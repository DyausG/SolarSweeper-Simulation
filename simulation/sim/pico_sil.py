"""Byte-accurate Software-in-the-Loop (SIL) emulator of the Raspberry Pi Pico H
(RP2040) firmware implementing the HW-V1-A / EC01 protocol contract.
"""
from __future__ import annotations

import hashlib
import json
import math
from dataclasses import dataclass, field
from typing import Any

from simulation.sim.config import BaselineConfig
from simulation.sim.environment import SolarPanelEnvironment
from simulation.sim.physics_3d import GantryPhysics3D
from simulation.sim.sensors_actuators import HardwarePlant

# Import authoritative host codec from design-baseline without modification
import protocol as wire_protocol  # noqa: E402


OP_HELLO = 0x01
OP_SESSION_BIND = 0x02
OP_ARM_PREPARE = 0x03
OP_DISARM = 0x04
OP_HOME = 0x10
OP_MOVE_ABS = 0x11
OP_ROLLER = 0x12
OP_WET_ZONES = 0x13
OP_STOP = 0x14
OP_KEEPALIVE = 0x15
OP_STATUS = 0x20
OP_FAULT_ACK = 0x21

KIND_REQ = 0
KIND_ACK = 1
KIND_NACK = 2
KIND_EVENT = 3


@dataclass
class FaultRecord:
    code: str
    acknowledged: bool = False


class PicoFirmwareSIL:
    """Emulates RP2040 firmware behavior, safety state machine, COBS/CRC16 framing,
    250 ms command lease timer, and 10 Hz paginated STATUS snapshot latching.
    """

    def __init__(
        self,
        cfg: BaselineConfig,
        phys: GantryPhysics3D,
        hw: HardwarePlant,
        env: SolarPanelEnvironment,
        commissioning_mode: bool = False,
        device_uid: str = "PICO-SS-HWV1-0001",
        boot_inhibit_ms: int = 0,
        forbid_wet_while_moving: bool = False,
    ) -> None:
        self.cfg = cfg
        self.phys = phys
        self.hw = hw
        self.env = env
        self.commissioning_mode = commissioning_mode
        self.device_uid = device_uid
        self.boot_inhibit_ms = boot_inhibit_ms
        self.forbid_wet_while_moving = forbid_wet_while_moving

        self.boot_id: int = 1
        self.session_id: int = 0
        self.last_seq: int = 0
        self.last_req_bytes: bytes | None = None
        self.last_resp_bytes: bytes | None = None

        self.config_hash = hashlib.sha256(
            json.dumps(cfg.params, sort_keys=True).encode("utf-8")
        ).hexdigest()[:12]
        self.firmware_hash = "sil-ec01-v1.0"

        self.state: str = "DISARMED"
        self.uptime_ms: int = 0
        self.event_seq: int = 0
        self.event_queue: list[bytes] = []

        # Safety & control outputs
        self.arm_cmd: bool = False
        self.stepper_enabled: bool = False
        self.reference_valid: bool = False
        self.homed_epoch: int = 0
        self.cmd_v_mm_s: float = 0.0
        self.target_x_mm: float = 0.0
        self.target_v_max_mm_s: float = cfg.speed_mm_s
        self.target_a_mm_s2: float = cfg.acceleration_mm_s2
        self.cmd_roller_rpm: int = 0
        self.roller_deadline_ms: int = 0
        self.cmd_wet_mask: int = 0
        self.wet_deadline_ms: int = 0

        # Homing sub-state
        self._home_phase: str = "IDLE"
        self._home_start_ms: int = 0
        self._home_left_x: float | None = None
        self._home_right_x: float | None = None

        # Command lease
        self.lease_deadline_ms: int = 0

        # Latched faults
        self.latched_faults: dict[str, FaultRecord] = {}
        self.stall_accum_ms: float = 0.0
        self.roller_jam_accum_ms: float = 0.0
        self.reset_pending_deadline_ms: int = 0
        self._stop_final_state: str | None = None

        # STATUS page latch cache (expires after 100 ms)
        self._sample_counter: int = 0
        self._latched_sample: dict[str, Any] | None = None
        self._latched_at_ms: int = -1000

        # Wire diagnostics
        self.discarded_frames: int = 0
        self.rx_frames: int = 0
        self.tx_frames: int = 0
        self.last_fault_time_ms: int | None = None
        self.packet_error_rate: float = 0.0

    def trigger_physical_reset_edge(self) -> None:
        """Simulate pressing the physical NO RESET momentary button (GP22)."""
        if self.state == "RESET_PENDING" and self.hw.chain_ok:
            if all(f.acknowledged for f in self.latched_faults.values()):
                self.latched_faults.clear()
                self.arm_cmd = True
                self.state = "READY_UNHOMED"
                self._emit_event("ARMED", {"boot": self.boot_id})

    def _emit_event(self, ev_name: str, extra: dict[str, Any] | None = None) -> None:
        self.event_seq += 1
        payload = {"ev": ev_name, "es": self.event_seq, "st": self.state}
        if extra:
            payload.update(extra)
        # Ensure payload <= 128 bytes
        raw = json.dumps(payload, separators=(",", ":"), sort_keys=True)
        if len(raw.encode("utf-8")) > 128:
            payload = {"ev": ev_name, "es": self.event_seq, "st": self.state}
        frame = wire_protocol.encode(
            OP_STATUS,
            payload,
            boot=self.boot_id,
            session=self.session_id,
            seq=self.event_seq,
            lease=0,
            kind=KIND_EVENT,
        )
        self.event_queue.append(frame)

    def _raise_fault(self, code: str, hard_disarm: bool = True) -> None:
        is_new = code not in self.latched_faults
        if is_new:
            self.latched_faults[code] = FaultRecord(code=code, acknowledged=False)
        self.reference_valid = False
        if is_new:
            self.last_fault_time_ms = self.uptime_ms
        if hard_disarm:
            self.cmd_v_mm_s = 0.0
            self.stepper_enabled = False
            self.arm_cmd = False
            self._stop_final_state = None
            self.state = "FAULT"
        else:
            self._begin_stop("FAULT")
        self.cmd_roller_rpm = 0
        self.cmd_wet_mask = 0
        self._apply_stop_outputs()
        if is_new:
            self._emit_event("FAULT", {"code": code})

    def _apply_stop_outputs(self) -> None:
        self.hw.apply_output_permissions(self.phys, self.arm_cmd, self.cmd_wet_mask)
        self._latched_sample = None  # Do not confirm a stop using a pre-stop latch.

    def _begin_stop(self, final_state: str) -> None:
        """Zero fluid/roller now, retain drive power only for a controlled stop."""
        self.cmd_wet_mask = 0
        self.cmd_roller_rpm = 0
        self.wet_deadline_ms = self.roller_deadline_ms = 0
        if final_state in ("DISARMED", "FAULT"):
            self.reference_valid = False
        # A subsequent STOP cannot downgrade a fault or a requested DISARM.
        if self.state == "FAULT" or self._stop_final_state == "FAULT":
            final_state = "FAULT"
        elif self._stop_final_state == "DISARMED":
            final_state = "DISARMED"
        self._stop_final_state = final_state
        self.state = "STOPPING"
        self._apply_stop_outputs()
        if not self.arm_cmd or not self.stepper_enabled:
            self._finish_stop()

    def _finish_stop(self) -> None:
        final_state = self._stop_final_state
        if final_state is None:
            return
        self.cmd_v_mm_s = 0.0
        self.stepper_enabled = False
        if final_state in ("DISARMED", "FAULT"):
            self.arm_cmd = False
        self.state = final_state
        self._stop_final_state = None
        self._apply_stop_outputs()
        # This event confirms applied command outputs, never physical rest.
        self._emit_event("OUTPUTS_OFF", {"ref": int(self.reference_valid)})

    def _make_ack(self, opcode: int, seq: int, extra: dict[str, Any] | None = None) -> bytes:
        payload: dict[str, Any] = {
            "ok": 1,
            "st": self.state,
            "aseq": seq,
            "wm": self.cmd_wet_mask,
            "ref": 1 if self.reference_valid else 0,
        }
        if extra:
            payload.update(extra)
        frame = wire_protocol.encode(
            opcode,
            payload,
            boot=self.boot_id,
            session=self.session_id,
            seq=seq,
            lease=0,
            kind=KIND_ACK,
        )
        self.tx_frames += 1
        return frame

    def _make_nack(self, opcode: int, seq: int, err_code: str) -> bytes:
        payload = {"ok": 0, "err": err_code, "st": self.state}
        frame = wire_protocol.encode(
            opcode,
            payload,
            boot=self.boot_id,
            session=self.session_id,
            seq=seq,
            lease=0,
            kind=KIND_NACK,
        )
        self.tx_frames += 1
        return frame

    def _latch_status_snapshot(self) -> dict[str, Any]:
        """Latch bounded STATUS snapshot across pages 0..3 with 100 ms cache expiry."""
        if self._latched_sample is not None and (self.uptime_ms - self._latched_at_ms) <= 100:
            return self._latched_sample

        self._sample_counter += 1
        self._latched_at_ms = self.uptime_ms
        hw_snap = self.hw.snapshot()
        phys_snap = self.phys.snapshot()
        self._latched_sample = {
            "id": self._sample_counter,
            "up": self.uptime_ms,
            "st": self.state,
            "x_est": int(hw_snap["as5600_estimated_um"]),
            "ref": 1 if self.reference_valid else 0,
            "flt_list": sorted(self.latched_faults.keys()),
            "hl": 1 if hw_snap["home_left"] else 0,
            "hr": 1 if hw_snap["home_right"] else 0,
            "ch": 1 if hw_snap["chain_ok"] else 0,
            "k1": 1 if hw_snap["k1_energized"] else 0,
            "wd": 1 if hw_snap["wd_health"] else 0,
            "rpm": int(round(phys_snap["roller_rpm"])),
            "wm": self.cmd_wet_mask,
            "en": int(self.stepper_enabled),
            "rc": self.cmd_roller_rpm,
            "ra": int(hw_snap["rail12act_mV"]),
            "ri": int(hw_snap["roller_current_mA"]),
            "bv": int(hw_snap["battery_terminal_mV"]),
            "bp": int(hw_snap["battery_protected_mV"]),
            "r5": int(hw_snap["rail5_mV"]),
            "bi": int(hw_snap["battery_mA"]),
            "wk": 1 if hw_snap["water_ok"] else 0,
            "lk": int(hw_snap["leak_adc_raw"]),
            "r12c": int(hw_snap["rail12ctrl_mV"]),
            "raw": int(hw_snap["raw_mV"]),
        }
        return self._latched_sample

    def handle_frame(self, frame_bytes: bytes) -> bytes | None:
        """Process a raw COBS+CRC16 wire frame from host and return encoded response frame."""
        self.rx_frames += 1
        try:
            pkt = wire_protocol.decode(frame_bytes)
        except ValueError:
            # Framing/CRC/JSON error where header identity cannot be trusted -> silent discard
            self.discarded_frames += 1
            return None

        op = pkt["opcode"]
        boot = pkt["boot"]
        sess = pkt["session"]
        seq = pkt["sequence"]
        lease_ms = pkt["lease_ms"]
        pl = pkt["payload"]

        # HELLO allowed with boot_id=0 for discovery
        if op == OP_HELLO:
            if boot not in (0, self.boot_id):
                return self._make_nack(op, seq, "BOOT")
            return self._make_ack(
                op,
                seq,
                {
                    "uid": self.device_uid,
                    "boot": self.boot_id,
                    "proto": 1,
                    "cfg": self.config_hash[:8],
                    "fc": len(self.latched_faults),
                },
            )

        # All other commands must match current boot_id
        if boot != self.boot_id:
            return self._make_nack(op, seq, "BOOT")

        # SESSION_BIND binds a fresh nonzero session while DISARMED or FAULT
        if op == OP_SESSION_BIND:
            if self.state not in ("DISARMED", "FAULT"):
                return self._make_nack(op, seq, "STATE")
            if sess == 0:
                return self._make_nack(op, seq, "SESSION")
            self.session_id = sess
            self.last_seq = seq
            self.last_req_bytes = frame_bytes
            self.reference_valid = False
            self.lease_deadline_ms = 0
            resp = self._make_ack(op, seq, {"sess": sess})
            self.last_resp_bytes = resp
            return resp

        if self.session_id == 0 or sess != self.session_id:
            return self._make_nack(op, seq, "SESSION")

        # Sequence validation & exact duplicate replay without lease renewal
        if seq == self.last_seq:
            if self.last_req_bytes == frame_bytes and self.last_resp_bytes is not None:
                return self.last_resp_bytes
            return self._make_nack(op, seq, "SEQ_CONFLICT")
        if seq < self.last_seq:
            return self._make_nack(op, seq, "SEQ_OLD")

        # Valid strictly increasing sequence
        self.last_seq = seq
        self.last_req_bytes = frame_bytes

        state_changing = op in (OP_ARM_PREPARE, OP_HOME, OP_MOVE_ABS, OP_ROLLER, OP_WET_ZONES, OP_KEEPALIVE)
        if state_changing and (lease_ms < 1 or lease_ms > self.cfg.command_lease_ms):
            resp = self._make_nack(op, seq, "LEASE")
            self.last_resp_bytes = resp
            return resp

        resp = self._dispatch_opcode(op, seq, lease_ms, pl)
        self.last_resp_bytes = resp
        return resp

    def _dispatch_opcode(self, op: int, seq: int, lease_ms: int, pl: dict[str, Any]) -> bytes:
        if op == OP_STATUS:
            page = pl.get("page")
            if not isinstance(page, int) or page < 0 or page > 3:
                return self._make_nack(op, seq, "RANGE")
            snap = self._latch_status_snapshot()
            if page == 0:
                p_data = {"ok": 1, "pg": 0, "id": snap["id"], "up": snap["up"], "st": snap["st"], "x": snap["x_est"], "ref": snap["ref"], "fc": len(snap["flt_list"])}
            elif page == 1:
                p_data = {"ok": 1, "pg": 1, "id": snap["id"], "up": snap["up"], "hl": snap["hl"], "hr": snap["hr"], "ch": snap["ch"], "k1": snap["k1"], "wd": snap["wd"]}
            elif page == 2:
                p_data = {"ok": 1, "pg": 2, "id": snap["id"], "up": snap["up"], "rpm": snap["rpm"], "wm": snap["wm"], "en": snap["en"], "rc": snap["rc"], "ra": snap["ra"], "ri": snap["ri"]}
            else:
                p_data = {"ok": 1, "pg": 3, "id": snap["id"], "up": snap["up"], "bv": snap["bv"], "bp": snap["bp"], "r5": snap["r5"], "bi": snap["bi"], "wk": snap["wk"], "lk": snap["lk"]}
            frame = wire_protocol.encode(
                OP_STATUS,
                p_data,
                boot=self.boot_id,
                session=self.session_id,
                seq=seq,
                lease=0,
                kind=KIND_ACK,
            )
            self.tx_frames += 1
            return frame

        if op == OP_FAULT_ACK:
            if self.state not in ("DISARMED", "FAULT"):
                return self._make_nack(op, seq, "STATE")
            fid = pl.get("fault_id")
            if not isinstance(fid, str):
                return self._make_nack(op, seq, "JSON")
            if fid == "*" or fid == "ALL":
                for rec in self.latched_faults.values():
                    rec.acknowledged = True
            elif fid in self.latched_faults:
                self.latched_faults[fid].acknowledged = True
            else:
                return self._make_nack(op, seq, "RANGE")
            return self._make_ack(op, seq, {"ack_f": fid})

        if op == OP_DISARM:
            self._begin_stop("DISARMED")
            return self._make_ack(op, seq)

        if op == OP_STOP:
            final = self.state if self.state in ("DISARMED", "FAULT") else (
                "READY_HOMED" if self.reference_valid else "READY_UNHOMED")
            self._begin_stop(final)
            return self._make_ack(op, seq)

        if op == OP_ARM_PREPARE:
            if self.state not in ("DISARMED", "FAULT"):
                return self._make_nack(op, seq, "STATE")
            if self.boot_inhibit_ms > 0 and self.uptime_ms < self.boot_inhibit_ms:
                return self._make_nack(op, seq, "STATE")
            if not self.hw.chain_ok or self.hw.faults.estop_pressed or self.phys.hard_limit_tripped:
                return self._make_nack(op, seq, "LIMIT")
            if self.hw.leak_adc_raw > 1000:
                return self._make_nack(op, seq, "LEAK")
            min_batt_mv = int(round(self.cfg.battery_run_min_V * 1000.0))
            if self.hw.battery_protected_mV < min_batt_mv:
                return self._make_nack(op, seq, "RAIL")
            if any(not rec.acknowledged for rec in self.latched_faults.values()):
                return self._make_nack(op, seq, "STATE")
            if self.hw.home_left or self.hw.home_right:
                if self.hw.faults.home_l_wire_break or self.hw.faults.home_r_wire_break:
                    return self._make_nack(op, seq, "LIMIT")
            self.state = "RESET_PENDING"
            self.reset_pending_deadline_ms = self.uptime_ms + 5000
            self.lease_deadline_ms = self.uptime_ms + lease_ms
            return self._make_ack(op, seq)

        if op == OP_KEEPALIVE:
            if self.state in ("DISARMED", "FAULT", "RESET_PENDING"):
                return self._make_nack(op, seq, "STATE")
            # Refresh command lease ONLY (never extend roller or wet pulse deadlines)
            self.lease_deadline_ms = self.uptime_ms + lease_ms
            return self._make_ack(op, seq)

        if op == OP_HOME:
            if self.state != "READY_UNHOMED":
                return self._make_nack(op, seq, "STATE")
            if self.hw.faults.home_l_wire_break or self.hw.faults.home_r_wire_break:
                self._raise_fault("LIMIT")
                return self._make_nack(op, seq, "LIMIT")
            self.state = "HOMING"
            self._home_phase = "SEEK"
            self._home_start_ms = self.uptime_ms
            self._home_left_x = None
            self._home_right_x = None
            self.stepper_enabled = True
            self.lease_deadline_ms = self.uptime_ms + lease_ms
            return self._make_ack(op, seq)

        if op == OP_MOVE_ABS:
            if self.state not in ("READY_HOMED", "MOVING") or (self.forbid_wet_while_moving and self.cmd_wet_mask > 0):
                return self._make_nack(op, seq, "REFERENCE" if not self.reference_valid else "STATE")
            x_um = pl.get("x_um")
            v_um_s = pl.get("v_um_s")
            a_um_s2 = pl.get("a_um_s2")
            if not all(isinstance(v, int) for v in (x_um, v_um_s, a_um_s2)):
                return self._make_nack(op, seq, "JSON")
            if not (0 <= x_um <= 1_200_000 and 1 <= v_um_s <= 25_000 and 1 <= a_um_s2 <= 100_000):
                return self._make_nack(op, seq, "RANGE")
            self.target_x_mm = x_um / 1000.0
            self.target_v_max_mm_s = v_um_s / 1000.0
            self.target_a_mm_s2 = a_um_s2 / 1000.0
            self.stepper_enabled = True
            self.state = "MOVING"
            self.lease_deadline_ms = self.uptime_ms + lease_ms
            return self._make_ack(op, seq, {"tx": x_um})

        if op == OP_ROLLER:
            rpm = pl.get("rpm")
            max_ms = pl.get("max_ms")
            if not all(isinstance(v, int) for v in (rpm, max_ms)):
                return self._make_nack(op, seq, "JSON")
            if not (0 <= rpm <= 60 and 0 <= max_ms <= 10_000):
                return self._make_nack(op, seq, "RANGE")
            if rpm > 0 and (self.commissioning_mode or self.phys.head_lifted):
                return self._make_nack(op, seq, "CALIBRATION")
            if self.state not in ("READY_HOMED", "MOVING"):
                return self._make_nack(op, seq, "STATE")
            if "ROLLER_JAM" in self.latched_faults:
                return self._make_nack(op, seq, "DRIVER")
            self.cmd_roller_rpm = rpm
            self.roller_deadline_ms = self.uptime_ms + max_ms if rpm > 0 else 0
            self.lease_deadline_ms = self.uptime_ms + lease_ms
            return self._make_ack(op, seq, {"rpm": rpm})

        if op == OP_WET_ZONES:
            mask = pl.get("mask")
            ms = pl.get("ms")
            cal = pl.get("cal")
            if not all(isinstance(v, int) for v in (mask, ms)) or not isinstance(cal, (int, str)):
                return self._make_nack(op, seq, "JSON")
            if not (0 <= mask <= 7 and 0 <= ms <= 5000):
                return self._make_nack(op, seq, "RANGE")
            if mask > 0 and ms > 0:
                if self.commissioning_mode:
                    return self._make_nack(op, seq, "CALIBRATION")
                if isinstance(cal, bool) or cal not in ("approved", "cal_v1", "c1", "synthetic-fixture", 1):
                    return self._make_nack(op, seq, "CALIBRATION")
                if self.state != "READY_HOMED":
                    return self._make_nack(op, seq, "STATE")
                if not self.hw.water_ok:
                    return self._make_nack(op, seq, "WATER")
                if self.hw.leak_adc_raw > 1000:
                    return self._make_nack(op, seq, "LEAK")
            self.cmd_wet_mask = 0 if ms == 0 else mask
            self.wet_deadline_ms = self.uptime_ms + ms if self.cmd_wet_mask > 0 else 0
            self.lease_deadline_ms = self.uptime_ms + lease_ms
            return self._make_ack(op, seq, {"wm": self.cmd_wet_mask})

        return self._make_nack(op, seq, "RANGE")

    def _integrate_plant(self, sub_dt_s: float) -> None:
        """Integrate stopping, physics, electrical/fluid hardware, and cleaning for sub_dt_s."""
        if sub_dt_s <= 0.0:
            return
        self.hw.apply_output_permissions(self.phys, self.arm_cmd, self.cmd_wet_mask)
        if self.state == "STOPPING":
            self._step_stopping(sub_dt_s)
        self.phys.step(
            cmd_v_mm_s=self.cmd_v_mm_s,
            cmd_roller_rpm=float(self.cmd_roller_rpm),
            k1_energized=self.hw.k1_energized,
            stepper_enabled=self.stepper_enabled,
            dt_s=sub_dt_s,
        )
        self.hw.step(
            phys=self.phys,
            arm_cmd=self.arm_cmd,
            wet_mask=self.cmd_wet_mask,
            stepper_enabled=self.stepper_enabled,
            dt_s=sub_dt_s,
        )
        self.env.step_cleaning(
            roller_x_mm=self.phys.x_mm,
            roller_rpm=self.phys.roller_rpm,
            contact_force_N=self.phys.normal_contact_N,
            head_lifted=self.phys.head_lifted,
            wet_mask=self.cmd_wet_mask,
            pump_flows_mL_s=self.hw.pump_flows_mL_s,
            dt_s=sub_dt_s,
            gantry_v_mm_s=self.phys.v_mm_s,
        )

    def _check_safety_interlocks(self, min_batt_mv: int) -> bool:
        """Apply output permissions and trip latched faults on chain/rail/leak violations. Returns True if faulted."""
        self.hw.apply_output_permissions(self.phys, self.arm_cmd, self.cmd_wet_mask)
        if self.arm_cmd and not self.hw.chain_ok:
            if self.hw.faults.estop_pressed:
                code = "ESTOP"
            elif self.hw.pico_reset_triggered and not self.hw.wd_health:
                code = "WATCHDOG_RESET"
            else:
                code = "LIMIT"
            self._raise_fault(code)
            return True
        if self.arm_cmd and self.hw.battery_protected_mV < min_batt_mv:
            self._raise_fault("RAIL")
            return True
        if self.hw.leak_adc_raw > 1000 and (self.cmd_wet_mask > 0 or self.arm_cmd):
            self.cmd_wet_mask = 0
            self._raise_fault("LEAK")
            return True
        return False

    def step(self, dt_s: float) -> None:
        """Advance Pico firmware RTOS loop, safety interlocks, motion planner, and plant."""
        dt_ms = int(round(dt_s * 1000.0))
        prev_uptime_ms = self.uptime_ms
        self.uptime_ms += dt_ms

        # Service TPS3431 external watchdog (unless fault simulates Pico hang)
        if self.hw.faults.watchdog_hang_at_s is None or self.hw.sim_time_s < self.hw.faults.watchdog_hang_at_s:
            self.hw.pulse_wdi(True)
            self.hw.pulse_wdi(False)

        # Check hardware watchdog reset event BEFORE plant actuation
        if self.hw.pico_reset_triggered:
            self.boot_id += 1
            self.session_id = 0
            self.last_seq = 0
            self.last_req_bytes = None
            self.last_resp_bytes = None
            self.uptime_ms = 0
            self.lease_deadline_ms = 0
            self.roller_deadline_ms = 0
            self.wet_deadline_ms = 0
            self._home_phase = "IDLE"
            self.arm_cmd = False
            self.stepper_enabled = False
            self.cmd_v_mm_s = 0.0
            self.cmd_roller_rpm = 0
            self.cmd_wet_mask = 0
            self.reference_valid = False
            self.state = "DISARMED"
            self._stop_final_state = None
            self._apply_stop_outputs()
            self.event_queue.clear()
            self.latched_faults["WATCHDOG_RESET"] = FaultRecord("WATCHDOG_RESET")
            self.last_fault_time_ms = 0
            self.hw.pico_reset_triggered = False
            self.hw.wd_health = True
            # The scripted ISR hang belongs to the interrupted firmware boot.
            # Reboot clears that execution fault, while the latch still blocks rearming.
            self.hw.faults.watchdog_hang_at_s = None
            self._integrate_plant(dt_s)
            return

        # Pre-actuation safety chain, brownout (11.5 V), leak, and low-water checks
        min_batt_mv = int(round(self.cfg.battery_run_min_V * 1000.0))
        if self._check_safety_interlocks(min_batt_mv):
            self._integrate_plant(dt_s)
            return

        if self.cmd_wet_mask > 0 and not self.hw.water_ok:
            self.cmd_wet_mask = 0
            self._emit_event("WATER_LOW")

        # RESET_PENDING timeout (5000 ms)
        if self.state == "RESET_PENDING" and self.uptime_ms >= self.reset_pending_deadline_ms:
            self._raise_fault("LEASE")
            self._integrate_plant(dt_s)
            return

        # Split sub-step at exact roller/wet deadline boundaries within (prev_uptime_ms, uptime_ms]
        split_ms_candidates: list[int] = []
        if self.cmd_roller_rpm > 0 and prev_uptime_ms < self.roller_deadline_ms <= self.uptime_ms:
            split_ms_candidates.append(self.roller_deadline_ms)
        if self.cmd_wet_mask > 0 and prev_uptime_ms < self.wet_deadline_ms <= self.uptime_ms:
            split_ms_candidates.append(self.wet_deadline_ms)

        if self.cmd_roller_rpm > 0 and self.roller_deadline_ms <= prev_uptime_ms:
            self.cmd_roller_rpm = 0
        if self.cmd_wet_mask > 0 and self.wet_deadline_ms <= prev_uptime_ms:
            self.cmd_wet_mask = 0

        cursor_ms = prev_uptime_ms
        for boundary_ms in sorted(set(split_ms_candidates)):
            sub_dt = (boundary_ms - cursor_ms) / 1000.0
            self._integrate_plant(sub_dt)
            cursor_ms = boundary_ms
            if self.cmd_roller_rpm > 0 and boundary_ms >= self.roller_deadline_ms:
                self.cmd_roller_rpm = 0
            if self.cmd_wet_mask > 0 and boundary_ms >= self.wet_deadline_ms:
                self.cmd_wet_mask = 0

        rem_dt = (self.uptime_ms - cursor_ms) / 1000.0
        self._integrate_plant(rem_dt)

        # Post-step safety chain / brownout / leak latch (catches faults triggered during this tick's physics/hw step)
        if self._check_safety_interlocks(min_batt_mv):
            return

        # Active motion/actuator command lease expiration check
        active_outputs = self.arm_cmd and self.lease_deadline_ms > 0 and self._stop_final_state is None
        if active_outputs and self.uptime_ms > self.lease_deadline_ms:
            self._raise_fault("LEASE", hard_disarm=False)
            return

        # Mechanical stall detection (encoder vs commanded motion divergence)
        if self.state in ("MOVING", "HOMING") and abs(self.cmd_v_mm_s) > 2.0:
            if self.phys.stepper_stalled:
                self.stall_accum_ms += dt_ms
            else:
                self.stall_accum_ms = max(0.0, self.stall_accum_ms - dt_ms)
            if self.stall_accum_ms >= 40.0:
                self._raise_fault("DRIVER")
                return
        else:
            self.stall_accum_ms = 0.0

        # Belt skew fault detection (excessive yaw skew > 0.15 deg -> > 2.2 mm rack)
        if abs(self.phys.yaw_skew_deg) > 0.15 and self.arm_cmd:
            self._raise_fault("BELT_SKEW")
            return

        # Roller jam current detection (DRV8876 > 0.85 A)
        if self.cmd_roller_rpm > 0 and self.hw.roller_current_mA > 850:
            self.roller_jam_accum_ms += dt_ms
            if self.roller_jam_accum_ms >= 60.0:
                self._raise_fault("ROLLER_JAM")
                return
        else:
            self.roller_jam_accum_ms = 0.0

        # Homing state machine
        if self.state == "HOMING":
            self._step_homing(dt_s)
        elif self.state == "MOVING":
            self._step_move_abs(dt_s)
        elif self.state == "STOPPING":
            if abs(self.cmd_v_mm_s) < 1e-9 and abs(self.phys.v_mm_s) < 1e-9:
                self._finish_stop()

    def _step_homing(self, dt_s: float) -> None:
        if (self.uptime_ms - self._home_start_ms) > 270_000:
            self._raise_fault("LIMIT")
            return
        if self._home_phase == "SEEK":
            self.cmd_v_mm_s = -5.0
            if self.hw.home_left and self._home_left_x is None:
                self._home_left_x = self.phys.left_x_mm
            if self.hw.home_right and self._home_right_x is None:
                self._home_right_x = self.phys.right_x_mm
            if self.hw.home_left and self.hw.home_right:
                assert self._home_left_x is not None and self._home_right_x is not None
                if abs(self._home_left_x - self._home_right_x) > self.cfg.params["home_agreement_mm"]:
                    self._raise_fault("LIMIT")
                    return
                self._home_phase = "BACKOFF"
                self.cmd_v_mm_s = 5.0
        elif self._home_phase == "BACKOFF":
            self.cmd_v_mm_s = 5.0
            if self.phys.x_mm >= 5.0 and not self.hw.home_left and not self.hw.home_right:
                self._home_phase = "REAPPROACH"
                self.cmd_v_mm_s = -1.0
        elif self._home_phase == "REAPPROACH":
            self.cmd_v_mm_s = -1.0
            if self.hw.home_left and self.hw.home_right:
                self.cmd_v_mm_s = 0.0
                self.stepper_enabled = False
                self.reference_valid = True
                self.homed_epoch += 1
                self.state = "READY_HOMED"
                self._home_phase = "IDLE"
                self._emit_event("COMPLETE", {"op": "HOME", "epoch": self.homed_epoch})

    def _step_move_abs(self, dt_s: float) -> None:
        err = self.target_x_mm - self.phys.x_mm
        dist = abs(err)
        if dist <= 0.15 and abs(self.phys.v_mm_s) <= 1.0:
            self.cmd_v_mm_s = 0.0
            self.stepper_enabled = False
            self.state = "READY_HOMED"
            self._emit_event("COMPLETE", {"op": "MOVE_ABS", "x_um": int(round(self.phys.x_mm * 1000.0))})
            return

        direction = 1.0 if err > 0 else -1.0
        # Trapezoidal deceleration distance v^2 / (2a) with proportional landing creep
        v_stop = math.sqrt(2.0 * self.target_a_mm_s2 * dist)
        v_creep = min(v_stop, max(0.6, dist * 4.5)) if dist < 4.0 else v_stop
        v_target = min(self.target_v_max_mm_s, v_creep)
        # Smooth ramp up / down
        dv = self.target_a_mm_s2 * dt_s
        cur_speed = abs(self.cmd_v_mm_s)
        if v_target > cur_speed + dv:
            v_cmd_mag = cur_speed + dv
        elif v_target < cur_speed - dv:
            v_cmd_mag = max(0.0, cur_speed - dv)
        else:
            v_cmd_mag = v_target
        self.cmd_v_mm_s = direction * v_cmd_mag

    def _step_stopping(self, dt_s: float) -> None:
        dv = self.cfg.acceleration_mm_s2 * dt_s
        if abs(self.cmd_v_mm_s) <= dv:
            self.cmd_v_mm_s = 0.0
        else:
            self.cmd_v_mm_s -= math.copysign(dv, self.cmd_v_mm_s)
