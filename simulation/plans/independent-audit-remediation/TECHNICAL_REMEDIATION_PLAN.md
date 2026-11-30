# SolarSweeper independent-audit remediation plan

**Status: P0-A boot/session correction implemented and tested. Independent re-review is pending. All later milestones are Not started.**

Prepared 16 November 2026 and updated 21 November 2026, Asia/Calcutta. This document and its [plain-English companion](PLAIN_ENGLISH_FIX_ROADMAP.md) record the implemented P0-A slice and the remaining plan. Physical engineering gates remain open.

## 1. Executive assessment and authority

The current system is a **partially closed-loop behavioral simulator with a working WebGL dashboard**. Rendered RGB influences vision and planning; encoded commands reach the virtual controller; simulated physical states influence cleaning and subsequent images. However, controllers also read privileged plant state, safety and timing behavior contradict EC01, telemetry validation is incomplete, and exported scenes are not equivalent physical plants.

The original audit records five passing test methods and 21 passing scenarios. Those are reproducible functional results, not adequate engineering acceptance. No finding demonstrates failure of an actual physical motor, relay, encoder, pump or other component. Hardware *emulation gaps* concern the virtual representation; *unmeasured physical assumptions* concern evidence that does not yet exist.

### Preserved authority and current evidence

- The locked authority is [HW-V1-A / EC01](../../../design-baseline/hardware-v1/README.md), including its [interface contract](../../../design-baseline/hardware-v1/interfaces.md), [electrical requirements](../../../design-baseline/hardware-v1/electrical.md), [mechanical requirements](../../../design-baseline/hardware-v1/mechanical-specification.md), [commissioning profile](../../../design-baseline/hardware-v1/bench/commissioning-profile.json) and [validation holds](../../../design-baseline/hardware-v1/validation.md).
- The [independent audit](../../reports/independent-audit-2026-11-16/INDEPENDENT_AUDIT.md), its scripts, logs, original reports and results are immutable historical evidence. New implementation evidence must go elsewhere.
- The planning review found the 43 audited simulation files unchanged. The authoring preservation check again found all 100 locked manifest entries matching. No application test suite was rerun for document creation: the current suite regenerates CAD assets and reports.
- Read-only planning probes reproduced retained ARM/K1/reference after leak, jam and lease faults; 95.36% stationary zero-RPM dust removal in ten seconds; a watchdog that remains healthy without WDI; and an exported lifted roller axis at Z=14 mm instead of 34 mm.
- The original native check used MuJoCo 3.3.7 and trimesh 5.2.1. It established MJCF loading, particular mass/coupling discrepancies and mesh defects. It did not establish full native-controller/cleaning parity.
- This workspace is not a Git repository. Use protected-file hashes and explicit checkpoints; do not claim a clean Git status or commit provenance.
- P0-A now has [implementation and verification evidence](../../reports/remediation/P0-A/2026-11-17-run1/TECHNICAL_REPORT.md): 20 focused methods, 25 complete-suite methods and 24 independently analyzed stop traces pass. All 393 protected files and 100 locked manifest entries match the pre-implementation snapshot. Broad tests ran in a disposable copy, preserving original CAD assets and reports.

Do not edit locked files or original evidence to obtain passing tests. Do not connect to or actuate physical hardware. A proposed sensing extension is a separate engineering-change investigation, not an approved EC01 modification.

### Evidence and source key

| Key | Concrete source or evidence |
|---|---|
| A | [Adversarial probe results](../../reports/independent-audit-2026-11-16/adversarial_results.json), with [reproduction script](../../reports/independent-audit-2026-11-16/adversarial_probes.py) |
| B | [Boundary probe results](../../reports/independent-audit-2026-11-16/edge_case_results.json), with [reproduction script](../../reports/independent-audit-2026-11-16/edge_case_probes.py) |
| N | [Native-engine and mesh results](../../reports/independent-audit-2026-11-16/engine_results.json), with [reproduction script](../../reports/independent-audit-2026-11-16/engine_audit.py) |
| F | [Pico behavior: `simulation/sim/pico_sil.py`](../../sim/pico_sil.py) |
| HW | [Electrical/fluid plant: `simulation/sim/sensors_actuators.py`](../../sim/sensors_actuators.py) |
| P | [Mechanical plant: `simulation/sim/physics_3d.py`](../../sim/physics_3d.py) |
| E | [Cleaning environment: `simulation/sim/environment.py`](../../sim/environment.py) |
| CFG | [Configuration/schema validator: `simulation/sim/config.py`](../../sim/config.py) |
| D | [Edge daemon: `simulation/edge/daemon.py`](../../edge/daemon.py) |
| C | [Cloud/orchestrator: `simulation/cloud/broker_backend.py`](../../cloud/broker_backend.py) |
| X | [CAD exporter: `simulation/cad_assets/export_cad.py`](../../cad_assets/export_cad.py) |
| V | [Vision pipeline: `simulation/edge/vision.py`](../../edge/vision.py) |
| CAM | [Synthetic camera: `simulation/edge/camera_synth.py`](../../edge/camera_synth.py) |
| UI | [WebGL/dashboard: `simulation/cloud/dashboard/app.js`](../../cloud/dashboard/app.js) |
| S | [Scenarios/evaluators: `simulation/sim/scenarios.py`](../../sim/scenarios.py) |
| T | [Existing suite: `simulation/tests/test_full_pipeline.py`](../../tests/test_full_pipeline.py) |
| PA | [P0-A implementation, tests and limits](../../reports/remediation/P0-A/2026-11-17-run1/TECHNICAL_REPORT.md), including red/green logs and isolated full-suite evidence |
| PT | [Independent P0-A raw-trace and preservation verification](../../reports/remediation/P0-A/2026-11-17-run1/trace_verification.json) |

Numbers after source keys refer to the original audited files; implementation has moved some locations. Use the P0-A report and current source hashes for changed code. Historical root causes remain in the matrix for traceability. “Confirmed” describes the original defect or evidence gap. P0-A corrections are explicitly identified below; partial corrections do not close an entire coupled finding. Physical-performance claims remain Needs evidence.

## 2. Complete 34-ID traceability matrix

Each audit ID has exactly one row. Priority is the implementation order, not a new physical-risk certification. Shared milestones deliberately fix coupled causes once.

| Audit ID | Type; confirmation/confidence | Component/source; root cause and impact | Smallest defensible remedy | Closure tests/evidence | Priority/phase |
|---|---|---|---|---|---|
| H01 | Original defect confirmed; P0-A correction verified in simulation, PA/PT; physical behavior Needs evidence | F:153,542,566,596; soft fault paths retain ARM/reference/K1 and do not implement the specified stop progression. Fault label does not prove inhibition. | Centralize fault policy. Leak/jam and hard trips inhibit required outputs/power; healthy lease/DISARM paths zero fluid/roller, decelerate, then disable/drop ARM. Invalidate reference as required. | Continued leak/jam/lease/DISARM traces of gates, K1, rails and displacement; fault cannot be acknowledged into resumed work. | P0-A |
| H02 | Original defect confirmed; P0-A correction verified, PA/PT; independent scheduler remains later | D:227; C:300,325; terminal host labels freeze the physical clock, including when STOP/DISARM were undelivered. | Continue plant/safety evolution after job termination. Distinguish stop requested, outputs acknowledged and independently observed settling. | Disconnected-serial stop remains unconfirmed until evidence exists; lease expires and plant settles; normal completion cannot freeze energized K1. | P0-A |
| H03 | Hardware emulation gap; Confirmed, high; A | F:124,380; D:203; missing boot inhibit, reset-edge independence, live-cause checks and persistent-identity failure behavior. | Model boot inhibit, released/fresh operator reset, cause-clear checks and persistent virtual boot identity. Host job start cannot synthesize GP22 permission. | Held reset, uncleared leak, reset timeout, identity-store failure, reboot and stale-session tests. Real flash/circuit behavior remains Needs evidence. | P0-B |
| H04 | Hardware emulation / observability gap; Confirmed, high; A | F:579–653; D:335–406; exact position/yaw/stall/injection flags replace sensor observations. A frozen encoder does not prevent completion. | Restrict controllers to observations and checked messages. Keep truth private to renderer/evaluator. Record unsupported downstream-slip protection explicitly. | Frozen/corrupt/missing encoder tests, controller-access checks and independent endpoint evaluation; no oracle BELT_SKEW pass. | P0-C |
| H05 | Simulator defect; Confirmed, high; fresh probe and A | E:175–201; positive scrub rate with neither translation nor rotation removes dust while idle. | Separate translating passive wipe, powered scrub and soaking; require relevant physical motion/contact for mechanical removal. | Zero-motion/no-flow mass invariant; translating, spinning, lifted and zero-contact controls. | P0-D |
| H06 | Simulator timing defect; Confirmed, high; A | F:477–571; integration precedes expiry checks and receipt time is not preserved through realistic scheduling. | Split integration at deadlines and apply outputs only over their valid intervals, using complete validated receipt time. | 1 ms dose, exact expiry, just-before/at/after receipt, late queue and duplicate replay tests; no extra 20 ms of actuation. | P0-B |
| H07 | Hardware emulation gap; Confirmed, high; fresh probe and A | HW:117–126; F:482,512; watchdog timer is controlled by injection state and repeatedly produces resets. | Advance watchdog independently from actual WDI edges; separate frozen MCU execution, assertion, reset and recovery. | Missing WDI trips without an injection flag; frozen MCU processes no commands; one boot increment per genuine reset assertion. | P0-B |
| H08 | Simulator permission defect; Confirmed, high; A | F:417–473; arbitrary calibration is accepted and later movement bypasses stationary dosing. | Require explicit profile/calibration provenance and maintain wet-ready/stationary/footprint conditions throughout the action. | Unknown calibration, wet-then-move, moved-then-wet, low water, leak and commissioning rejection tests. | P0-D |
| H09 | Software/integration defect; Confirmed, high; A/N | CFG:139–179; D:289; locked schema constants and many types are bypassed while invalid records are published. | Fully validate commissioning records against the unchanged schema; use a separate synthetic full-cleaning schema/version; reject or quarantine invalid records. | Draft 2020-12 negative tests for constants, types, nullability and required fields; invalid records cannot count as delivered valid telemetry. | P1-A |
| H10 | Visualization/export defect and test weakness; Confirmed, high; N | X:127–157; concatenated touching shells pass a reverse-edge test even when welded edges have four incident faces. | Repair offending solids or export separate valid components within semantic assemblies; use independent topology checks. Do not blindly Boolean-union an entire machine. | Welded edge/vertex manifold, winding, degeneracy and intersection checks; duplicated faces rejected; 7 semantic assemblies remain usable. | P1-C |
| H11 | Visualization/kinematic defect; Confirmed, high; fresh calculation and N | P:91; X:442–468; UI:32; inconsistent rotation convention lowers the roller under a “lifted” state. | Adopt one right-handed transform convention and test world coordinates across implementations. | Axis Z=24 mm nominal and Z=34 mm after a 10 mm lift in Python/WebGL/MuJoCo; no negative contact pose hidden by flags. | P1-C |
| H12 | Hardware emulation gap / baseline contradiction; Confirmed, high; B | F:537; loaded 11.5 V protected-battery minimum is ignored in favor of literal 10.4 V. | Enforce the operational cutoff separately from any documented brownout assumption; no new lower operating permission. | Threshold boundary, loaded-sag and recovery tests; operation at 11.254 V is inhibited; physical filtering/hysteresis remains Needs evidence. | P0-D |
| M01 | Software/protocol defect; Confirmed, high; A | F:240–315,423; wrong-kind requests, sequence-zero/reused binds, bool-as-int and incomplete payload checks undermine authority. | Enforce kind, session/sequence and per-opcode schemas; add finite-number checking around the unchanged reference codec. | Wrong kind, stale/reused session, bool, unknown field, nonfinite exponent, duplicate key, malformed frame and exhaustion tests; rejected requests preserve outputs/lease. | P0-B; parser expansion P1-A |
| M02 | Confirmed; narrow stop-page consistency/freshness checks added in P0-A, PA; full gap remains open | D:236–289; F:204; partial identity/age checks, stale latch reuse and private-state/fabricated fields produce misleading records. | Version/check pages and their boot/session/sample/uptime/age; obtain values/faults from messages; invalidate caches across reset/rebind. | Foreign header, mixed page, mismatched uptime, missing page, event gap and rollover tests; unsupported rail readings stay invalid/null. | P1-A; minimum message support P0-C |
| M03 | Confirmed; stop subset corrected/verified in P0-A, PA/PT; other command/abstention gaps open | D:349,382,419,447; failed commands advance phases and reinspection can ignore abstention. | Require matching applied-state evidence, bounded failure transitions and abstention at every inspection; clear job-local state appropriately. | Dropped/NACK/late/foreign ACKs cannot advance cleaning; occluded reinspection cannot wet; repeat-job state is isolated. | P1-B; stop subset P0-A |
| M04 | Hardware emulation / native-integration gap; Confirmed, high; N | X:493–525; inferred moving mass is about 20.686 kg, shaft is uncoupled and servos do not express the modeled drive authority. | Establish explicit assumed mass/inertia/transmission/limit parity, then connect MuJoCo through the common actuator/sensor boundary. | Native import/step, mass, pose, limit and shaft tests followed by controller/contact/cleaning/scenario runs; physical parity remains Needs evidence. | P1-C → P2-B |
| M05 | Export/integration gap; Confirmed with qualification, high; N | X:411,531,645; URDF needs importer configuration; Webots is a nonphysical HTTP follower. Invalid URDF syntax was not established. | Make imports reproducible and document capabilities; retain Webots follower scope until separately implemented/tested. | URDF loads with documented path handling; all engine labels distinguish load-only, follower and integrated execution. | P1-C |
| M06 | Confirmed; P0-A independent traces and unsafe mutations added, PA/PT; broader evaluator/TCP gaps open | S:292–454; T:225,238; final labels/counts substitute for trajectory requirements; HTTP test bypasses TCP serving. | Add independent trace invariants and evaluator mutation tests; exercise actual HTTP sockets and missing commissioning/negative cases. | Unsafe copied outcomes fail; required second pass/fault identity cannot be omitted; stop-time/output criteria and real TCP requests are checked. | P1-B; focused regressions start P0-A |
| M07 | Software/persistence defect; Confirmed, high; A | D:297–314; C:208; JSONL is not loaded after restart and the live stack has no durable outbox path. | Add durable SQLite outbox, acknowledged removal and idempotent ingestion; never replay actuator commands. | Kill/restart with pending records, crash before/after acknowledgement, duplicate delivery and reconnect tests. | P1-D |
| M08 | Software/integration gap; Confirmed, high | C:24,65,179; S:227; callback dispatch, in-memory storage/static companion rows and sequential child loops are presented as broader integration. | Label current substitutes; add optional real Mosquitto path and genuinely concurrent shared ingestion/storage workload. | Actual broker loss/reconnect; 50 simultaneous 10 Hz producers through shared broker/database; measured delivery/latency/resources. | P1-D → P2-C |
| M09 | Original defect confirmed; bounded integration corrected and verified, PA/PT; physical coast Needs evidence | P:204–224; velocity is assigned directly after computing a bounded acceleration, corrupting deceleration evidence. | Integrate signed bounded acceleration, including reversal and stopping; report the same physical derivative. | Derived delta-v/delta-t agrees with reported acceleration; no instant reversal; controlled stopping regression. | P0-A |
| M10 | Unmeasured physical assumption / simulator modeling gap; Confirmed gap, high; physical accuracy Needs evidence | CFG:108; P:151,249; unused belt stiffness and reduced contact/torsion equations are described too strongly. | Declare reduced-model scope, cross-check baseline equations and parameter sensitivity, then calibrate extensions. | Analytical cases, stiffness/force/geometry sensitivity and explicit uncertainty; force/compliance bench comparison remains held. | P2-A |
| M11 | Hardware emulation gap / unmeasured assumptions; Confirmed gap, high | HW:167–205; ideal position/tach/current and simplified relay/rails conceal sampling, current-limit and electrical behavior. | Provide legitimate sensor interfaces first; later model quantization, timestamps, pulse observations, limiter and relay response. | Dropout/quantization/unwrap/tach/limiter/release tests; distinguish DRV8876 roller current from INA226 battery/RAW sensing. | P0-C → P2-A |
| M12 | Unmeasured physical assumption / fluid modeling gap; Confirmed gap, high | HW:145; E:138–154; prime, delay, pressure, waste and residual flow are absent or inconsistently accounted. | Track tank, lines, deposition, runoff and waste; introduce explicitly uncalibrated pressure/flow/drip terms before fitting measurements. | Conservation, priming, blocked-line, exhausted-tank and post-cutoff flow cases; installed-flow evidence remains held. | P2-A |
| M13 | Simulator/perception gap; Confirmed, high; A/B | V:74,107,173,216; known ROI, centroid-only zone choice, renderer palette and unused temporal history limit generality. | Explicit transforms and uncertainty; intersect full detections with zones/ROI; test unfamiliar imagery and temporal claims. | Cross-zone/edge patches, glare/occlusion, transform perturbation and held-out/native-image tests; no ground-truth image labels supplied to inference. | P2-A |
| M14 | Visualization/metric claim defect; Confirmed, high | E:229; dashboard metric; a soiling formula is called IEC PR without yield/irradiance inputs. | Rename to synthetic soiling performance index in API/UI/reports; leave true PR unavailable until a justified model/data path exists. | Labels and schema agree; no claim of measured IEC PR; a later PR implementation must use final/reference yield inputs. | P1-B |
| M15 | Confirmed; terminal clock freeze corrected in P0-A, PA; blocking scheduler/target-Pi timing still open | D:45,151,349; V:218; blocking work/retries cost no virtual time and the display invents a latency floor. | Independent host/MCU/hardware scheduling; declared delay injection; separate host wall measurement from simulated latency; remove unsupported Pi claims. | Slow vision/storage/transport can expire leases; 50 ms scheduling checked independently of 20 ms plant calls; later real Pi RSS/latency/thermal traces. | P0-B → P2-D |
| M16 | Software/CLI/API defect; Confirmed, high; B | CLI:185,194; C:197,269,414–490; serve dispatch and invalid inputs can return misleading success or exceptions. | Correct modes, bound/validate requests and return actual outcomes; unknown scenario/fault does not silently succeed. | Serve-with-scenario binds a server; malformed JSON/types/IDs receive intentional errors; failed start/stop is not success. | P1-B |
| L01 | Software/resource gap; Confirmed, high | D:127,294; F:151; C:127; unbounded history/events and synchronous consumers can exhaust or block the process. | Bound buffers, consume events, expose overflow and separate durable work from control execution. | Long-run queue/memory checks and slow/failing-consumer tests; loss is counted rather than hidden. | P1-D |
| L02 | Software/path-boundary weakness; Confirmed in source, high; actual disclosure Not reproduced | C:421; lexical prefix is not resolved directory containment. | Use resolved ancestry plus an explicit URL-decoding policy. | Sibling-prefix, traversal and encoded-path requests fail; existing valid assets still load. | P1-B |
| L03 | Simulator precision defect; Confirmed, high; A | F:479; P:226; independently rounded clocks/steps drift with partition size. | One integer clock and fractional pulse accumulator. | Sub-millisecond/partition-invariance tests; total commanded steps do not accumulate per-tick rounding error. | P0-B |
| L04 | Visualization defect / unmeasured geometry assumption; Confirmed, high | X:252,276,284; stationary motor body rotates with shaft; added envelopes look authoritative. | Separate fixed and rotating parts; retain semantic assemblies and label surrogate/module/reservoir dimensions. | Motor stays fixed; shaft rotates; exported metadata and UI identify assumed geometry. | P1-C |
| L05 | Software/protocol boundary defect; Confirmed, high; B | F:168,257; valid maximum boot identities overflow response JSON. | Budget worst-case identity/metadata sizes and avoid unnecessary payload duplication; keep required identity information available. | Maximum u64/u32 values serialize without an exception within 128-byte payload/160-byte frame limits. | P1-A |
| L06 | Confirmed. P0-A stop and synthetic settling indicators now expire independently within 500 ms. Broader UI gaps remain open. | UI:139,154,239,484,597; stale values persist, selector/mesh claims are hardcoded, fallback fails. | Add age/source/capability labels, server-derived selector/verification state, shader checks and usable no-WebGL fallback. | 500 ms stale display, disconnected polling, no-WebGL/shader failure and non-A03 start tests; labels reflect evidence. | P1-B |

The “high” in the confirmation column is confidence in the stated source defect or evidence gap, not a replacement for the audit severity embedded in each ID. The original severity inventory remains 12 HIGH, 16 MEDIUM and 6 LOW findings.

### Coupled work and priority adjustments

- H01/H02/M03/M06 share stop-state evidence and regression work. Implement one stop-policy/observation path, not several competing fault handlers.
- H03/H06/H07/M01/M15/L03 share clock, scheduling and authority boundaries. M01 authority checks and M15 scheduling foundations enter P0 because rearming/replay and lease safety depend on them; broader parser/performance coverage continues later.
- H04/M02/M11 share observation provenance. Minimum legitimate messages/sensor interfaces are prerequisites for P0-C; complete schema/page and physical sensor fidelity remain later work.
- M09 moves from general modeling repair into P0-A because stopping evidence cannot be credible with an acceleration calculation that is not integrated.
- H10/H11/M04/M05/L04 share export transforms, component semantics and engine metadata. Kinematic parity precedes full native dynamics.
- M07/M08/L01 share bounded asynchronous delivery and durable ingestion. Their closure is not established by callback counters.

## 3. Design decisions, alternatives and constraints

### D1. Separate controller, physical world and supervisory job

Introduce a runner that owns simulation time and advances physical/electrical safety behavior independently of a job's FSM state. A completed/failed job stops issuing work, not the world's clock. Host communication failure cannot prevent lease/watchdog expiry. An explicit debug world-freeze, if retained, must be clearly labeled as such and excluded from stop-validation evidence.

Maintain distinct evidence for stop requested, request accepted, commanded outputs zero, relay open, rail decay and physical settling. Never infer physical rest from an ACK. If delivery fails, display a pending/unconfirmed stop and let the independently advancing protection path operate.

Use cause-specific stop policy: a hard chain/watchdog interrupts power independently; leak/jam follow their required output/power inhibition; healthy lease/DISARM stopping zeros fluid/roller, decelerates, then disables/drops ARM. No fault path automatically resumes a job. Reference validity follows the baseline requirements, including rehoming after disarm/fault/reset as applicable.

**Alternative rejected:** freezing all state on terminal FSM labels. It hides stored energy and permits false safety outcomes.

### D2. One clock and independent scheduled execution

Use one integer simulation timebase. Apply an output over only the interval in which it is valid, splitting integration at validated receipt, action/lease expiry, watchdog and relay events. Preserve receive time through queues. Duplicate messages cannot renew a lease or repeat an action.

Schedule host keepalive, MCU work, WDI completion, sensor updates and rendering separately. Preserve the declared model periods; exact deadlines must not be quantized to the caller's 20 ms integration interval. WDI edges come from completion of MCU safety/control work. A frozen MCU executes no parsing/planning and generates no autonomous heartbeat; hardware still advances.

Keep modeled delay, host wall-time measurement and target-Pi timing in separate fields. Delayed vision, disk and network consumers must not stop the simulated clock. A host wall-time timing profile may be added later; it cannot silently substitute for deterministic scenario time.

**Alternative rejected:** merely reducing the global step size until current examples look correct. That does not fix ownership of time, receive-time authority or independent hardware behavior.

### D3. Observable controller interfaces

Define immutable actuator-output, sensor-observation and diagnostic-truth records. The runner owns the plant and device models. Controllers receive only timestamped, valid sensor observations or validated wire messages. Renderers and independent evaluators may read diagnostic truth; they cannot feed it back as an installed sensor.

Actuator records identify the simulated drive command/step accounting, enables, roller output, pump mask, ARM and WDI events. Sensor records identify the encoder observation, NC switches/chain, sampled rails/current, tach/float/leak states, age and validity. Exact fields are constrained by the existing hardware/protocol contracts; do not add fictitious installed sensors to satisfy tests.

Sensor-only endpoint detection can use the shaft estimate, with uncertainty. An independent evaluator compares it with actual simulated carriage truth. A belt skip downstream of the shaft encoder can therefore produce an undetected protection limitation. That outcome must remain an open safety capability, not be relabeled successful safe operation.

### D4. Profiles, reset authority and wire/schema contracts

- Preserve EC01's raised-head commissioning profile and unconditional nonzero roller/wet inhibition. Keep hypothetical contact/cleaning profiles visibly separate.
- Simulation-only calibration IDs, surrogate ROI, mass values and flow coefficients must identify their assumed source. An explicitly configured synthetic calibration enables exploration, not physical permission.
- The daemon cannot press its own physical reset. Add an independent simulated operator/reset event; headless fixtures may schedule it explicitly after boot and valid ARM_PREPARE. Held buttons, stale edges and uncleared causes do not qualify.
- Implement a persistent virtual-device boot identity store and fail-inhibited behavior. This models authority semantics; it does not implement or validate RP2040 flash wear leveling.
- Keep the twelve opcodes, COBS/CRC, header identity, 128-byte payload and 160-byte frame bounds. Harden validation in simulation-owned code without modifying the locked reference codec.
- Use the unchanged Draft 2020-12 commissioning schema. Define the full-cleaning simulation schema separately, proposed name `ss.sim.full.v1`; never call it a new approved hardware revision.
- Document/version compact page fields and their mapping. Validate kind, opcode, identity, sequence, requested page, sample ID, uptime, age and event continuity. Populate values from messages, or mark them invalid/null.

**Alternative rejected:** removing locked schema constants or changing EC01's thresholds to fit the current demonstration.

### D5. MuJoCo-first native integration

Keep the built-in plant as the lightweight backend and add MuJoCo as an optional backend behind the same controller-facing boundary. Do not claim parity by loading a model or by animating motor targets from HTTP state.

Proceed in this order:

1. Verify portable imports, units, semantic components, mesh validity, nominal/home/end/lift poses and fixed motor geometry.
2. Supply explicit mass/inertia assumptions and limits. The present URDF's 1.7 + 0.99 + 0.31 kg split may be used as a declared provisional model budget, not a measured machine mass.
3. Verify nominal 60 mm/revolution shaft/carriage transmission. Model slip/flex separately rather than constraining away the fault that a scenario intends to inject.
4. Advance native mechanics from actuator outputs and derive observations through sensor models. An unlimited perfect endpoint servo is not a stepper/torque model.
5. Initially drive the common empirical cleaning environment from native physical pose, contact and motion. Then progressively integrate native contact and camera rendering, revalidating perception when imagery changes.
6. Run the controller and scenarios through this native path, comparing common requirements and justified numerical tolerances rather than demanding identical floating-point trajectories.

Webots remains an explicitly labeled follower/export until separately implemented and runtime-verified. URDF import settings are part of the reproducible adapter; the audit did not establish malformed URDF XML. Keep Gazebo/Isaac/PyBullet status untested until direct evidence exists.

### D6. Proposed sensing-extension trade study — unapproved engineering change

Compare **paired independent linear carriage sensing** with **calibrated camera tracking of both carriage positions**. Do not choose a part or recommend an architecture before completing the comparison.

Evaluate both against the same cases: differential slip/racking, common-mode slip relative to commanded/shaft movement, obstruction, sensor stuck/dropout, delayed/stale frames, obscured markers, glare and calibration drift. Camera tracking must operate on pixels; the renderer must depict the actual fault geometry, not expose coordinates directly to perception.

For each candidate record:

- Absolute and differential measurement uncertainty across the full stroke; relationship to endpoint <=1 mm, skew plus uncertainty <=1 mm and dual-home agreement <=0.5 mm requirements.
- Sampling, processing, communication and stop latency. Derive the available budget from fault growth, stopping displacement and uncertainty; do not invent a universal safe camera frame rate.
- Detectability, diagnostic coverage, independence/common-cause failures and behavior under missing observations.
- Calibration method, drift/maintenance needs, camera field of view/occlusion, mounting feasibility, cable routing, interfaces, environmental sensitivity, cost and supplier evidence.

Reject candidates that cannot meet the required observability/budget. If neither is adequately supported, recommend no architecture yet and list the measurements needed. Otherwise recommend the simplest defensible candidate with a documented comparison and remaining uncertainty. Part selection, hardware installation/wiring, baseline adoption and physical use require separate engineering review/approval. EC01 conformance cannot inherit capabilities from this proposal.

### D7. Durable integration and restrained UI changes

Retain plain JavaScript/WebGL and SQLite. Use a durable SQLite outbox with delivery acknowledgement and idempotent sample identity based on device/boot/session/sample. A publisher crash must not erase pending samples; telemetry recovery must never replay motor commands.

Add an optional local Mosquitto integration profile while preserving the labeled callback backend for lightweight development. Put broker/database work behind bounded queues outside the safety loop; report overflow and failed delivery. Use truly concurrent producers through one shared broker/ingestion/repository for fleet evidence.

Keep scenario IDs. Add capability/profile/result classification so a required protection that cannot be observed remains Needs evidence/Unsupported, not a fabricated safety PASS. Separate safety acceptance, model-consistency acceptance and empirical cleaning-effectiveness acceptance.

Expose backend/profile/synthetic status, telemetry age/source, operator reset, requested-versus-confirmed stopping, actual modeled rail decay and an event timeline. Rename the soiling proxy. Derive selector/mesh labels from server/evidence state and provide an accessible non-WebGL diagnostic view.

## 4. Milestones, dependencies and proof of closure

Only P0-A is **Implemented; awaiting review**. All eleven later milestones are **Not started**. Each is a separate reviewable implementation unit. Partial progress in a coupled finding does not close its remaining requirements.

| Milestone | Status | Bounded work and dependencies | Observable completion gate; regression/rollback concerns |
|---|---|---|---|
| P0-A — Stop authority and continued settling | Implemented; awaiting review | First slice: cause-specific fault/stop policy, continued physical evolution, truthful stop confirmation and acceleration integration; add independent trace regressions. | Leak, jam, lease, normal completion and lost-stop cases keep evolving; required outputs and K1 inhibit in the specified order; rails decay and mechanics settle under stated model assumptions. Reject instantaneous reversal, faulted reactivation and false confirmed stop. |
| P0-B — Time, lease, watchdog and reset authority | Not started | After P0-A: integer clock, event-boundary integration, independent scheduling/WDI/reset, boot/session authority and fractional pulse accumulation. | Test one millisecond doses and boundaries immediately before/at/after expiry; missed WDI, frozen MCU, receive backlog, duplicate replay, held reset and identity-store failure. No repeated synthetic boots or new authority after expiry. Recheck P0-A traces under changed scheduling. |
| P0-C — Sensor-only control | Not started | After P0-B and minimum legitimate wire-observation support: remove truth/injection reads from controllers; provide timestamped observation interfaces. | Frozen/corrupt/missing observations influence decisions correctly. Independent endpoint truth can disagree and fail acceptance. Undetectable downstream slip remains an open protection gap. Regressions must not be “fixed” by adding oracle readings. |
| P0-D — Battery, dosing and cleaning invariants | Not started | After P0-A–C: 11.5 V permission, profile/calibration/ROI checks, stationary dosing and motion-dependent cleaning. | No authorized operation below limit; no incompatible movement during wet pulse; zero motion/rotation/no-flow cannot mechanically clean; lifted/no-contact tests remain invariant; commissioning outputs remain zero. Never tune empirical rates solely to recover old pass percentages. |
| P1-A — Complete wire and telemetry contracts | Not started | After P0 authority/observability: parser/schema validation, coherent wire pages, max-size responses and invalid-record handling. | Reject malformed, foreign, mixed, stale, bool/nonfinite/unknown-field and oversized inputs without state/lease effects. Maximum identities fit. Locked commissioning and synthetic-cleaning records validate against their actual schemas. |
| P1-B — Independent acceptance and truthful UI/API | Not started | After P0 and required P1-A contracts: strengthen scenario evaluators, ACK/error/abstention handling, CLI/API/path checks, metric labels, freshness/fallback/event display. | Known unsafe mutations fail; A04 requires its intended second pass; all stages respect abstention. Actual TCP requests exercise serving. Stale data is marked at 500 ms. Lost serial stop cannot appear confirmed. Recheck valid existing dashboard/control paths. |
| P1-C — Export parity and native adapter foundation | Not started | After stable observation/output boundary: repair topology/lift/motor grouping; verify imports, explicit assumed mass/inertia, limits and shaft transmission; add optional MuJoCo adapter. | Independent geometry checks pass; nominal/lift/end transforms and fixed motor agree; no inferred 20.686 kg moving plant; declared 60 mm/rev transmission and force/limit assumptions are tested. Adapter cannot expose truth to controllers. Keep untested engines labeled. |
| P1-D — Durable local integration | Not started | After P1-A identity/schema and independent safety scheduling: SQLite outbox, idempotent ingestion, bounded queues/events and optional Mosquitto profile. | Restart/crash/reconnect preserves pending samples and prevents duplicate logical records; no actuator replay; broker/database errors cannot block safety time. Verify real TCP and MQTT transport separately. |
| P2-A — Reduced-model calibration and sensing study | Not started | After P0 invariants: baseline equation checks, mechanics/fluid inventories/sensor sampling/vision calibration; complete the unapproved sensing comparison. | Analytical cases, sensitivity, conservation and held-out image tests pass. Model coefficients carry sources/uncertainty. Recommendation records capability limits and approval holds. Physical accuracy remains open without measurement. |
| P2-B — Progressive full MuJoCo integration | Not started | After P1-C adapter and P0-C isolation; use P2-A models as justified: native contact, actuator/sensor behavior, cleaning, rendering and scenarios. | Both backends run declared controller/scenario paths through the same interfaces; native traces satisfy common invariants and justified tolerances. Image changes require fresh perception evaluation; no hidden replay or perfect-servo bypass. |
| P2-C — Real concurrent fleet | Not started | After P1-D: 50 simultaneous 10 Hz producers through shared broker/ingestion/database; render actual fleet state. | Measure 500 msg/s offered load, delivered/unique/lost records, latency distributions, queue depth and resources over a declared sustained interval. No unexplained loss/deadlocks; sequential child loops do not qualify. Resource acceptance must be stated for the measured host rather than borrowed from the architecture plan. |
| P2-D — Target-Pi timing and physical correlation | Not started | After stable functionality and equipment/review availability: actual Pi capture/inference/control/storage workload and separately approved bench correlation. | Record actual Pi model/RAM/software, latency distribution/RSS/thermal behavior and keepalive performance. Physical claims require calibrated instruments and approved fixtures. Missing equipment leaves the gate open, not a passing skip. |

### Concrete acceptance conventions

These are **simulation acceptance conventions**, not measured physical limits:

- For P0-A, retain at least two seconds of post-terminal traces and continue longer if the configured model has not settled. Record every transition and physical substep rather than only rounded dashboard snapshots.
- Distinguish electrical output inhibition from residual mechanical motion/fluid. A proposed simulator “settled” indicator requires absolute traverse speed <=0.1 mm/s and roller speed <=0.2 rpm continuously for 100 ms; these numerical display/test thresholds must not be called hardware safety limits.
- Check the baseline <=20 ms relay-release budget and <1 V switched-rail decay within 1000 ms against the configured electrical model. Passing that model check does not validate a real relay or capacitor network.
- For healthy controlled stopping at configured 25 mm/s and 100 mm/s², cross-check the nominal 3.125 mm deceleration calculation separately from hard-power-cut coast. Actual coast remains unmeasured.
- Deadline acceptance uses exact simulated receive/expiry times; caller step partition must not create a further active interval. KEEPALIVE cannot extend roller or wet action duration.
- Commissioning always prohibits nonzero roller/wet actions. Nominal cleaning requires an explicitly synthetic profile/calibration; neither authorizes physical contact.
- Coverage/removal percentages must be separated by contamination class. A high overall dust score cannot excuse a failed stubborn-material requirement. Set empirical effectiveness targets from an explicit model/experiment objective, never from whatever the current runner happens to produce.

### Suggested commands and safe evidence generation

P0-A's focused suite and isolated broad-test wrapper now exist. Create future test groups only during their approved milestones. Run from the workspace root with a new artifact destination:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
python -m unittest discover -s simulation/tests -p 'test_remediation_p0_a.py' -v
python simulation/tests/run_p0_a_verification.py --artifacts-dir simulation/reports/remediation/P0-A/<new-run>/broad
```

Use the wrapper for the existing full suite: it copies simulation and baseline inputs into a temporary directory, runs the asset/report-producing tests there and retains logs only at the new destination. Scenario caches now use temporary directories. Running the original suite directly can still regenerate CAD assets. Do not run original audit reproduction scripts blindly: several write into original evidence. Transfer counterexamples into new regression fixtures instead.

For every milestone:

1. Check locked manifest hashes and original audit-evidence hashes. Read current instructions and inspect differences from the audited source. Save a pre-milestone checkpoint outside protected directories.
2. Demonstrate that new independent negative tests reject the known bad behavior. Avoid tests that merely mirror the new implementation's state labels.
3. Implement only the approved milestone. Record exact commands, environment, configuration, random seeds, assumptions and failures.
4. Save raw traces and new reports in a separate phase/run directory, proposed location `simulation/reports/remediation/<milestone>/<run-id>/`; never overwrite the original audit.
5. Run focused regressions and newly relevant broader checks. Inspect output/settling traces, not only exit codes. Broker/native/Pi tests need explicit availability and evidence status; an unavailable prerequisite is Not tested/Needs evidence.
6. Recheck protected hashes. Update this plan and the companion's phase status only with linked closure evidence, then stop for review.

Rollback if a change weakens safety authority, leaks ground truth into control, fabricates telemetry, hides loss, corrupts protected files or fails prior safety invariants. Restore the pre-milestone implementation/checkpoint while retaining failure evidence. Never roll back to a weak evaluator to make the result green.

## 5. Visualization inventory and demonstration acceptance

| Surface today | What is actually visible or animated | Limitation to repair or disclose |
|---|---|---|
| WebGL CAD scene | Seven semantic OBJ assemblies, translated bridge/head, roller and shaft rotation | Lift direction is wrong; fixed motor rotates; topology claim is hardcoded; scalar/yaw diagnostics do not establish faithful deformation or collision rendering. |
| Contamination texture | Synthetic dust, stubborn material and wetness updates from environment payload | Appearance is a model visualization; it is not measured PV cleanliness or conserved fluid volume. |
| Camera/vision panel | Synthetic overhead RGB, detection boxes, zones and inspection output | Heuristic inference, known renderer ROI, partial uncertainty handling and stale image/inspection relationships need labels/tests. |
| Hardware/mechanics panel | Numerical position, force, yaw, rail, battery, current, flow and fault values | Some are exact truth or fabricated nominal fields rather than legitimate observations. Display source, validity and age. |
| Events/faults | Fault injection, requested/confirmed stop and synthetic settling indicators | P0-A checks wire output evidence and expires the stop/settling indicators independently of fleet retrieval. Targeted browser checks passed. General freshness and the event timeline remain open. |
| Fleet/history | One live primary, literal companions and in-process job history | Static companions must be labeled or replaced; durable storage and real concurrent ingestion are not demonstrated. |
| Headless runner | Repeatable scenario execution and generated reports | Current evaluators omit key safety/latency/class-specific effectiveness criteria and write artifacts into fixed locations. |

Keep the frontend. Add only the state feedback, event/freshness/provenance indicators and mechanism corrections necessary to assess behavior.

The scoped final demonstration must show:

1. Backend, execution profile, synthetic status, geometry/calibration provenance and capability limitations.
2. Boot inhibit, independent simulated operator reset and home seek/backoff/reapproach; correct reference acquisition.
3. Parked/masked inspection with image age, transform, detections and abstention. A live camera frame must not be confused with an old inspection result.
4. Dry cleaning changing contamination through actual modeled motion/contact.
5. Move to a station, verified stationary bounded wetting, pumps off and subsequent bounded cleaning. Zone masks alone do not prove flow.
6. Reinspection and bounded retry, or justified abstention/incomplete-cleaning result. The demo must not always force COMPLETED.
7. Leak, jam, lease expiry, MCU freeze and serial loss: show request receipt, applied outputs, K1/rails and continued motion/flow settling. Unknown communication remains visibly unconfirmed.
8. Correctly raised geometry, stationary motor body and native backend execution after parity/integration gates pass.
9. Restart-safe telemetry and actual MQTT/fleet behavior only after their respective tests supply evidence.

Improved visuals do not close hardware validation. The native backend badge must distinguish model loading, pose parity, controller integration and physically correlated fidelity.

## 6. Physical holds, open decisions and risks

### Unchanged EC01 physical holds

| Hold | Evidence still required; simulation cannot supply it |
|---|---|
| Actual module/contact | Module identity, maker cleaning guidance, dimensions, ROI, recess/rear clearance and permitted contact. |
| Purchased mechanics/native solids | Exact part interfaces, fit, guards, rail/capture/anchor behavior, belt/clamp capacity, measured moving/head mass and force/clearance maps. |
| Electrical/drive | Reviewed exact wiring/parts, motor phase/current/torque-speed, limiter, relay release/transients, backfeed, watchdog-to-RUN and held-reset/startup behavior. |
| Stopping/capture | Scope plus independent position/motion traces; hard/WD/lease faults and uncertainty; baseline stopping reserve acceptance. Commanded deceleration is not measured power-cut coast. |
| Fluid/contact | Installed pump calibration, prime, pressure/flow, selective wetting, off-drip/siphon, containment, wet head mass, abrasion and force trials. |
| Firmware/HIL | Versioned compiled Pico SDK source/build and actual parser/scheduling/pulse/GPIO/HIL evidence. Python behavior is not compiled RP2040 SIL. |
| Pi/runtime | Actual target Pi capture/inference/keepalive/persistence load, RSS, throttling, temperature and latency evidence. |
| Sensing engineering change | Completed comparative recommendation, accuracy/latency/failure budget, installation review and explicit approval before hardware adoption. |

G1–G5 remain Not run/Not released as specified by the baseline. This task does not authorize procurement, installation, force testing, fabrication, charging changes or any physical actuation.

### Open decisions and confidence

- **Chosen, high confidence:** MuJoCo first, staged full integration; optional local Mosquitto plus durable SQLite; retain the frontend; preserve EC01/original evidence; compare sensing methods before recommendation.
- **Open by design:** sensing architecture recommendation, exact parts/installation and baseline adoption. The trade study must produce a recommendation or an explicit evidence blocker; implementation cannot choose silently.
- **Needs physical evidence:** torque/coast/contact, relay/current/rail transients, installed flow/drip, actual mass/inertia, sensor uncertainty and stopping budget. Confidence in present physical accuracy is low or unknown.
- **Needs later software evidence:** native end-to-end scenarios, broker restart delivery, sustained concurrent fleet and actual Pi timing. Existing load/handler tests do not close these.
- **Integration risk:** removing truth shortcuts may worsen apparent scenario success. Preserve the failed protection result and explain the sensing limit; never restore the shortcut.
- **Model risk:** fixing stationary cleaning/contact/flow may invalidate current removal percentages. Reassess assumptions separately from safety correctness.
- **Concurrency risk:** other work may change this shared workspace. Inspect current hashes/differences before each slice; do not overwrite unrelated edits.
- **Compatibility risk:** telemetry names, stop-state labels and runtime destinations will change. Update paired consumers/tests in the same approved slice; preserve the locked wire authority and clearly version simulation-only records.

## 7. P0-A implementation record and review handoff

**P0-A — Stop authority and continued settling: Implemented; awaiting review.** See the [technical result](../../reports/remediation/P0-A/2026-11-17-run1/TECHNICAL_REPORT.md) and [plain-English explanation](../../reports/remediation/P0-A/2026-11-17-run1/PLAIN_ENGLISH_REPORT.md).

The 17 November review rated the first version PARTIAL. The dashboard freshness correction separated state from fleet polling and added independent 500 ms deadlines. The subsequent review reproduced previous-boot confirmation and superseded-session replay. The follow-up binds serial evidence to its observed boot/session, checks server publication order, and requires settling evidence for the current session. Missing or unordered identity evidence leaves the stop unconfirmed or unknown. A dashboard server restart requires a page reload because publisher lifetimes are unordered. The scoped checks pass and independent re-review is pending. [First review](../../reports/remediation/P0-A/2026-11-17-review1/REVIEW.md) · [Sign-off findings](../../reports/remediation/P0-A/2026-11-21-signoff-review/adversarial.log) · [Technical report](../../reports/remediation/P0-A/2026-11-17-run1/TECHNICAL_REPORT.md)

Cause-specific inhibition, controlled DISARM/lease stopping, integrated bounded acceleration and continued post-terminal evolution are implemented. The daemon distinguishes request acceptance, fresh serial output confirmation and simulated physical settling. Lost or partial delivery remains pending; it retries DISARM without renewing work permission. Repeated STOP cannot downgrade DISARM/fault. The headless runner observes at least two seconds after the applied terminal state. Minimum shared-interface additions are integer STATUS page-2 fields `en` (stepper enabled) and `rc` (requested roller RPM); framing, opcodes and locked files are unchanged. Full message/schema and sensor-only control repairs remain later.

| P0-A acceptance item | Current evidence/status |
|---|---|
| Regressions reject original unsafe behavior | Initial 12 methods produced 15 assertion failures including subtests; retained before logs/traces and checkpoint. |
| Focused regression and independent trace acceptance | 20 focused methods and 24 raw stop traces pass, including both directions, leak/jam/lease, hard chain/overtravel, STOP ordering, loss/reconnect, stale/foreign/mixed observations and ten unsafe mutations. |
| Continued normal completion and broader compatibility | 25 methods pass in the isolated complete suite, including the original 21-scenario loop. Existing broad evaluator weaknesses remain open. |
| Dashboard freshness, fleet independence and boot/session provenance | All 15 dashboard regressions and two actual snapshot replays pass. Live browser checks passed for confirmation, watchdog invalidation, old-session replay and recovery. Fleet fault injection and precise deadlines were tested in JavaScript. [Dashboard tests](../../reports/remediation/P0-A/2026-11-21-identity-correction/after_tests.log) · [Browser observations](../../reports/remediation/P0-A/2026-11-21-identity-correction/browser_observations.md) |
| Numerical model cross-check | Controlled DISARM travel 3.130 mm in either direction versus nominal continuous 3.125 mm; retained 20 ms ramp explains the small difference. Rail falls below 1 V in 460 ms after inhibition in this configured model. |
| Preservation | 393 protected files unchanged; 100/100 baseline manifest hashes match. Before checkpoint, raw traces, source hashes and review diff retained separately. |
| Physical stopping, electrical and fluid performance | Needs evidence. Ideal relay, exponential rails and coast assumptions were not physically validated. No hardware was connected or actuated. |
| Exact timing, watchdog/reset and observation authority | Not implemented by P0-A; P0-B/P0-C remain Not started. Current direct plant reads and shared Python execution remain limitations. |

The known stationary-cleaning, wet/profile and low-battery defects also remain open. Soil can still change during post-stop observation because H05 is not repaired here. CAD/native-engine repair, sensing selection/calibration, broker installation and fleet work were excluded. Model consistency does not release any EC01 physical hold.

Stop here for review. P0-B is the next planned milestone only after a separate execution decision. The handoff checks retain 34 unique matrix IDs, matching companion coverage, consistent milestone statuses, valid links and unchanged protected evidence; no later work is marked complete.
