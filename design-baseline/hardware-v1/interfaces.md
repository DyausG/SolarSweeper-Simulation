# Pico / Pi / CSED contract v1

This is a new interface specification, not a claim that historical C++, TinyFSM, model, MQTT, dashboard or database code has been ported. Pico H C++ SDK firmware is a future implementation. Pi Linux daemon owns inspection/job planning; only Pico generates STEP timing, limits commands and controls actuator permission. Model/network processes cannot drive GPIO or bypass interlocks. Native USB CDC serial, nominal115200 host setting (USB transport is packetized), one daemon connection, bounded input queue of four frames.

## Framing and identity

Each frame is `COBS(header || UTF8_payload || CRC16) || 00`. Header little-endian `<BBBBQQIHH`, exactly28 bytes: version u8=1, kind u8 (0 request,1 ACK,2 NACK,3 event), opcode u8, flags u8=0, boot_id u64, session_id u64, sequence u32, lease_ms u16, payload_length u16. Payload maximum128 bytes, canonical compact UTF-8 JSON object; integer physical units only. CRC16-CCITT-FALSE over header+payload, polynomial0x1021, initial0xFFFF,no reflection,xorout0; CRC appended little-endian. Check vector `123456789 -> 0x29B1`. Maximum decoded158 bytes / encoded160 including delimiter. On oversized/invalid frame discard through next delimiter; no actuator change or lease extension. Reject nonzero flags, unsupported version, non-object JSON, duplicate keys, nonfinite values and unknown mandatory fields.

`boot_id` is the device's persistent monotonically increasing64-bit boot counter, combined with its constant device UID in HELLO metadata; atomic wear-levelled storage must be implemented/tested. If monotonic persistence fails, actuators remain inhibited. Pi chooses fresh unpredictable nonzero64-bit `session_id` using OS random for each connection. HELLO is the only request allowed with boot_id0 (discovery); it returns current boot ID, UID, hardware/firmware/config/protocol IDs and an unarmed state. SESSION_BIND echoes current boot ID and new session ID while disarmed; it cannot arm K1. A replacement session invalidates all queues, position reference and leases. Device-reset/reconnect never restores a motion command. CRC is corruption detection, not authentication; remote actuation still needs application authorization and transport security.

Sequence numbers strictly increase1..0xFFFFFFFF per session, no wrap; rebind while disarmed before exhaustion. Exact duplicate of most recent request may return its cached result, **without reapplying or refreshing lease**; same sequence with different bytes is NACK_SEQ_CONFLICT. Older/reordered frames rejected. New sequence required forKEEPALIVE. Deadline is complete validated frame RECEIPT time on Pico plus accepted lease1..250 ms, never delayed application time or Pi clock. Queue entries retain receive time and expire before application; processing backlog cannot manufacture new lease life. Initial host renewal50 ms. ACK means applied output state, not physical rest.

## Commands

All opcodes/responses carry the header identity. Configuration is compiled/checked on Pico for initial bench; remote commands cannot enlarge limits, redefine zero or change current/stop settings. After module measurement, load a versioned signed-off fixture profile while disarmed and record its hash. Units are mm multiplied1000 (`x_um`), mm/s multiplied1000 (`v_um_s`), rpm integers, milliseconds and integer bit masks.

| Opcode | Request payload / allowed state | Applied result and bounds |
|---|---|---|
| 0x01 HELLO | `{}`; any state, query only | Identity, protocol, config and fault summary; no output change. |
| 0x02 SESSION_BIND | `{}` with fresh nonzero session; DISARMED/FAULT only | Clear pending work/lease; bind session, remain physically unarmed. Faults are not cleared. |
| 0x03 ARM_PREPARE | `{}`; valid session, all present fault CAUSES cleared, reset released, NCchainhealthy; latched fault acknowledged if recovering | RESET_PENDING for<=5000ms with all outputs zero. Fresh physical RESET edge and expectedK1 rise clears eligible fault latch into READY_UNHOMED; never resumes a job. UnexpectedK1 rise before valid reset edge faults. |
| 0x04 DISARM | `{}`; any bound state | Pumps/roller zero, bounded controlled stop if healthy, ARMLOW after stop; hard stop path still immediate. Rehome required. |
| 0x10 HOME | `{}`; READY_UNHOMED |5mm/s seek,<=1300mm/270s; bothsideedges agree<=0.5mm,5mm backoff withbothclearing,1mm/s reapproach. Failuretoclear or mismatch faults. No independent axis squaring. |
| 0x11 MOVE_ABS | `{"x_um":...,"v_um_s":...,"a_um_s2":...}`; READY_HOMED | x0..1200000 and smaller approved ROI; v1..25000,a1..100000. Single bounded target; no unbounded jog. ACK exposes accepted target; COMPLETE event when measured/estimated endpoint criterion met. |
| 0x12 ROLLER | `{"rpm":0..60,"max_ms":0..10000}`; referenced coupon/cleaning state | Initially20 rpm trial; motor zero before reversal (direction fixed in profile). Nonzero requires lifted/contact-test permit or approved cleaning profile. New command cannot bypass jam latch. |
| 0x13 WET_ZONES | `{"mask":0..7,"ms":0..5000,"cal":id}`; stopped, referenced, wet-ready | Bits A/B/C from sleeve-left in calibrated image coordinates; actuator_type=`peristaltic`. Nonzero requires known water level, no leak, approved flow calibration and safe footprint. ms0 ormask0 means OFF. Duration is a hard deadline even if KEEPALIVE continues. |
| 0x14 STOP | `{}`; any bound state | Immediate fluid/roller OFF, healthy MCU-controlled deceleration then disable; return STOPPING then OUTPUTS_OFF and reference-validity event. Physical rest requires independent verification. |
| 0x15 KEEPALIVE | `{}`; active/ready leased state | New sequence refreshes command lease only, not action duration, home time cap or safety permissions. |
| 0x20 STATUS | `{"page":0..3}`; any state | Paginated<=128-byte status blocks plus timestamp/sample-age fields. Query does not renew lease. |
| 0x21 FAULT_ACK | `{"fault_id":...}`; stationary/disarmed | Records acknowledgement only. Physical release/reset and fault remediation still required. Cannot clear E-stop electronically. |

Queries may use lease0; state-changing commands1..250. STOP/DISARM also accepted withlease0 for the current bound identity. Invalid requests NACK with code and unchanged applied state. No queued sequence may execute after stop, session change or fault. New ROLLER/WET/MOVE updates must be state-compatible; first integration uses stationary dose then bounded traverse, not moving target spray. Repeated cleaning retries are capped in the Pi planner and never bypass Pico action deadlines.

ACK payload names `ok`, `state`, `applied_seq`, `act_mask`, `ref` within payload limit; target/status detail is separately paginated. ERROR codes:VERSION,LENGTH,CRC,JSON,SESSION,BOOT,SEQ_OLD,SEQ_CONFLICT,STATE,RANGE,LIMIT,WATER,LEAK,RAIL,DRIVER,REFERENCE,LEASE,BUSY,CALIBRATION. Frame corruption that prevents trusted header identification is silently discarded with a diagnostic counter; never ACK guessed identity. State transitions and faults emit events with Pico uptime and monotonic event sequence; Pi detects gaps and requests STATUS.

## Telemetry and measurement truth

Expose the following to the daemon; it publishes to a versioned local MQTT/event schema and persistence service when that source exists. No MQTT dependency is allowed in the safety loop. Report units, source, sample timestamp/age and validity for every measured value. Each record includes device UID, boot/session, event sequence, configuration hash, protocol/firmware version and `synthetic=false` for genuine hardware records.

| Field group | Required values / interpretation |
|---|---|
| Position | commanded target, commanded steps, `x_estimated_um` from unwrapped shaft angle, `reference_valid`, homed epoch, source=`drive_shaft`, angle/magnet status, mismatch flag. `x_actual_um=null` unless independent linear measurement is installed. |
| Safety | E-stop/chain healthy, homeL/homeR, hard-chain trip, K1 coil energized, watchdog health, latched fault IDs, reset state, deadline remaining, state and reason. Hard individual switches may need manual diagnosis because their coil chain reports aggregate trip only. |
| Actuation | ENN, roller requested/measured rpm and age, DRV fault/current, wet-zone requested/applied3-bit mask, actuator_type=`peristaltic`, pulse deadline and calibration ID. Applied mask does not prove fluid flow. |
| Power | battery V/A and sensor validity,5V-at-Pi,12_CTRL,12_ACT, raw bus, driver diagnostics; temperature readings only where instrumented. Nominal voltages are not telemetry. |
| Fluid | float state/200 mL calibration, leak raw value/calibrated state, estimated delivered volume and error from pump calibration. Remaining volume is estimated, not a continuous tank measurement. |
| Cleaning | inspection image ID, transform/calibration ID, ROI/mask, model ID/confidence/abstention, bounded job ID, before/after images, measured/estimated water, energy and completion/fault outcome. |

Publish10 Hz MCU state,1 Hz slow power/fluid, immediate faults; host marks missing updates stale at500 ms for display. That UI threshold does not replace250 ms command lease or230 ms watchdog. Disconnect/restart does not replay database actions. Store receive timestamps plus device uptime; network latency must not masquerade as control latency. Preserve raw records for fault reconstruction.

EC01 wire-page consistency: STATUSpage0 latches a bounded sample and returns `id`; pages1..3 must carry the sameid and deviceuptime. Cache expires after100ms; missing/mismatched pages are partial/invalid, never silently merged. Compact wire names and units are implemented/versioned with firmware; the [stored telemetry schema](bench/telemetry-schema.json) is a host-merged record, not one128-byte payload. Keep actual position/terminalbattery voltage null unless actually measured; protected_battery differs from raw/shunt and terminal voltage.

The external watchdog now resetsPicoRUN as well as cuttingK1 in normalRUN mode. After this reset, newbootidentity/session/physicalreset/homing are required. Persistent boot journal must avoid flash erase inRUN and fit verified startup/watchdog timing. PROGRAM is a physical service mode with coilchain open and actuatorfeeds removed; not a protocol permission. Firmware in the [full-frame raised-head profile](bench/commissioning-profile.json) rejects all nonzero roller/wet actions regardless of model/network input. No firmware is claimed implemented by these interface changes.

## First integrated cycle and remaining software work

Fixed overhead image with head parked -> calibrated panel XY grid -> operator-confirmed or evaluated perception zones -> planner intersects footprint with approved ROI -> fresh session/physical reset/home -> bounded move -> stationary calibrated zone pulse -> bounded cleaning traverse -> outputs off/park -> after-image and telemetry storage. Three-zone cleaning is only claimed after measured wetting/roller mixing shows useful selectivity. Learned inference may abstain; manual zones remain a control baseline.

Daemon integration must replace historical valve identifiers with actuator type and3-bit wet mask, implement applied-state ACK handling, command leases, faults and null/estimated values. Recover or newly implement source with a build/version manifest. Benchmark2 GB Pi RSS/latency/temperature under camera and telemetry; if memory fails, reopen Pi/mode choice and budget. Host codec tests are documentation support only: MCU parser, scheduler, pulse timing, HIL replay/fuzz tests and physical stop evidence remain outstanding.
