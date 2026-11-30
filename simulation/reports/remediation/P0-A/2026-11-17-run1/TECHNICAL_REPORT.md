# P0-A — Stop authority and continued settling

**21 November 2026 · Boot/session correction implemented and tested. Independent re-review is pending.**

The latest sign-off review reproduced two additional failures. The UI treated every identity change as a new freshness stream, and the HTTP payload exposed the controller's current identity without binding the cached serial result to its actual source. Rebooting could renew a previous boot's observation. Switching to a superseded session could restore both affirmative indicators. [Sign-off probes](../2026-11-21-signoff-review/adversarial.log)

The simulator now retains the identity from validated serial STATUS pages and publishes it alongside the observation. The HTTP server assigns snapshot revisions while holding the simulator's lock. A publisher token scopes those revisions to one server lifetime, and a world revision distinguishes scenario reloads. The dashboard compares full-width decimal-string wire IDs for equality. EC01 boot counters are per device, the simulator can recreate a controller at boot 1, session IDs are random, wire sequences are per session, and simulated clocks do not order HTTP responses across scenario reloads. The presentation revision leaves firmware and wire authority as before. [Locked interface contract](../../../../../design-baseline/hardware-v1/interfaces.md) · [Implementation](../../../../cloud/dashboard/app.js)

The dashboard rejects superseded publications before processing any badge. A current boot or session change clears previous display evidence. Serial confirmation requires a matching nonzero session and fresh validated STATUS evidence. The synthetic quiet interval starts again for the current boot/session and uses its own 500 ms display deadline. Rendering suppresses an affirmative terminal label if the stop badge lacks confirmation. The state poll still bypasses the HTTP cache and fleet polls run independently. A page pins its first valid publisher. A server-process restart leaves the indicators unknown until the page reloads because the two publishers have no shared ordering contract. This assumes an intact simulator API and provides no wire authentication or physical validation.

The previous source failed seven of 17 tests, including the two exact review reproductions. The corrected source passed all 15 dashboard tests and two tests that replay actual simulator payloads. All 25 isolated Python tests passed, including the 21 scenarios. In the live browser, watchdog reboot cleared confirmation, replay of the old session restored neither badge, and fresh evidence from the replacement session restored both. [Before](../2026-11-21-identity-correction/before_tests.log) · [Dashboard tests](../2026-11-21-identity-correction/after_tests.log) · [Actual snapshot replay](../2026-11-21-identity-correction/review_probe.log) · [Isolated suite](../2026-11-21-identity-correction/full_suite/full_suite.log) · [Browser checks](../2026-11-21-identity-correction/browser_observations.md) · [Preservation](../2026-11-21-identity-correction/preservation.json)

## Earlier dashboard freshness correction, 21 November 2026

The 17 November independent review rated P0-A **PARTIAL** because dashboard polling failures could leave affirmative stop and settling labels on screen and a fleet failure could hide a fresh pending stop. That review remains the historical record. [Independent review](../2026-11-17-review1/REVIEW.md)

The dashboard now gives serial confirmation and synthetic settling independent 500 ms freshness deadlines. The budget starts when the state request begins. Reported serial age also reduces the confirmation budget. Repeated plant snapshots and serial timestamps cannot renew their respective evidence. The state request bypasses the HTTP cache. A timer expires the labels even if polling hangs, and state updates proceed independently of fleet retrieval. Stop-related FSM labels also become stale or unknown when stop evidence expires or is unavailable. [Dashboard implementation](../../../../cloud/dashboard/app.js)

Seven regression tests failed on the previous implementation. All nine final dashboard tests passed, covering failed and hung requests, delayed responses, repeated and older data, advancing plant time with unchanged serial evidence, pending-stop display during fleet failures, and recovery. The fresh isolated Python run passed all 25 tests, including the 21 scenarios. [Before log](../2026-11-21-review-correction/before_tests.log) · [After log](../2026-11-21-review-correction/after_tests.log) · [Isolated suite](../2026-11-21-review-correction/full_suite/full_suite.log)

Live browser acceptance passed for the observed stop confirmation, expiration with repeated paused snapshots, recovery when the simulator resumed, and expiration after server shutdown. Browser testing of fleet failures and precise timing was **Not tested**. Those cases are covered by the deterministic JavaScript tests. Browser timers depend on the page being able to run. The page rechecks freshness on visibility change. General dashboard freshness remains P1-B and physical behavior remains unmeasured. [Browser observations](../2026-11-21-review-correction/browser_observations.md) · [Preservation verification](../2026-11-21-review-correction/preservation.json)

## Original implementation evidence, 17 November 2026

Only P0-A was implemented. No physical hardware was connected or actuated. The locked HW-V1-A/EC01 baseline and original audit evidence were preserved. Later milestones remain Not started. The [plain-English explanation](PLAIN_ENGLISH_REPORT.md) describes the same result without the implementation detail.

## Changes and rationale

- **Cause-specific stopping:** [Pico behavior](../../../../sim/pico_sil.py), starting at `_raise_fault`/`_begin_stop`, now zeros fluid/roller commands and invalidates reference appropriately. Leak, jam and hard faults remove ARM/drive permission. Healthy lease expiry and DISARM use STOPPING, decelerate, then disable/drop ARM. A later STOP cannot downgrade a pending DISARM or fault. FAULT_ACK does not resume work. STOP alone can retain referenced ready permission; its existing lease is still allowed to expire if the following DISARM is lost.
- **Applied outputs:** [HardwarePlant](../../../../sim/sensors_actuators.py) applies ideal relay/gate permission immediately without advancing time or delivering an extra dose. It does not erase charged rails or residual motion. The existing relay remains instantaneous and rail/coast coefficients remain assumptions.
- **Motion integration:** [GantryPhysics3D](../../../../sim/physics_3d.py) integrates the configured signed 100 mm/s² bound instead of assigning requested speed directly. Position follows the ramp/coast interval. Obstacle/contact fidelity and pull-out torque assumptions were not calibrated.
- **Truthful stop state:** [EdgeDaemon](../../../../edge/daemon.py) reports EMERGENCY_STOP_PENDING or COMPLETING until matching, fresh, consistent wire STATUS pages show disarmed/fault state, invalid reference, K1 off and zero actuator command bits. Missing, foreign, mixed-uptime or old evidence cannot confirm a stop. Failed DISARM is retried without renewing the work lease. Acknowledgement, output confirmation and physical rest are distinct.
- **Continued settling:** [Live orchestrator](../../../../cloud/broker_backend.py) keeps its world active after terminal jobs and while an emergency stop is unconfirmed. Pending stops are not logged as completed jobs. An explicit debug world-pause remains labeled separately; E-stop resumes physical updates. The [headless runner](../../../../sim/scenarios.py) observes at least two seconds after terminal state, longer until settled, with a ten-second failure bound and a P0-A acceptance guard. Its transient cache now uses an isolated temporary directory.
- **Narrow UI/API support:** The dashboard shows requested/unconfirmed versus serial-confirmed outputs and separately labeled synthetic settling. The stop endpoint reports acceptance and actual confirmation state, rather than returning an unconditional completed-stop label.

Minimum shared-interface prerequisites were limited to two integer command observations on simulation STATUS page 2: `en` (stepper enabled) and `rc` (requested roller RPM). Framing, opcodes and locked baseline files did not change. Older/missing fields leave the new host's stop unconfirmed. Full protocol/schema/observability repair remains P0-B/P0-C/P1-A.

## Verification and measured simulator results

| Evidence | Result |
|---|---|
| [Initial regressions](before_tests.log) | Initial 12-method suite produced 15 assertion failures including subtests against the original implementation. |
| [Final focused suite](after_tests.log) | 20 methods pass. Cases include both directions, leak, jam, lease, STOP/DISARM ordering, hard chain/overtravel, complete/partial message loss, reconnect, foreign/stale/inconsistent observations, background progression, headless settling and ten unsafe trace mutations. |
| [Isolated complete suite](acceptance_verification/full_suite.log) | 25 methods pass, including the original 21-scenario loop. CAD/report-producing tests run only in a disposable copy. Existing broad tests do not close their unrelated audit gaps. |
| [Independent raw-trace analysis](trace_verification.json) | 24 inhibition/settling traces pass checks independent of the production settling predicate; powered acceleration derivative is at most 100 mm/s², with zero reported-versus-derived error in the fixture. |
| [Raw trace files](after_traces) | Unrounded command, ARM/ENN, K1, rail, pump flow, position, velocity, acceleration, roller RPM and reference samples retained. At least two seconds follow the applied terminal state, with the last 100 ms within the declared quiet limits. |

Controlled DISARM travel is **3.130 mm in either direction**, versus the baseline nominal continuous deceleration calculation of 3.125 mm. The 0.005 mm difference is consistent with the retained 20 ms command ramp. Lease deceleration is separately checked from detected expiry. In the configured model, leak/jam remove K1 at detection; the switched rail falls below 1 V **460 ms after inhibition**. Mechanical motion and roller rotation continue settling rather than being forced to zero by a job label. These are model results, not measured relay or stopping performance.

Lost serial delivery leaves EMERGENCY_STOP_PENDING even after the independent plant trace shows inhibited, settled outputs. Reconnection can provide the missing wire confirmation. A STOP delivered before a lost DISARM still reaches lease inhibition. Confirmation does not assert physical rest; that diagnostic is explicitly `simulated_plant_truth`, with <=0.1 mm/s, <=0.2 rpm, zero modeled pump flow for 100 ms.

The retained regression fixture's per-step command/output changes and raw trace checks establish configured behavior. They do not establish sub-20 ms sensing latency, exact lease/action boundaries or physical waveforms. JavaScript syntax was checked with `node --check`; this milestone did not perform a new browser visual acceptance session or real MQTT/native-engine test.

## Preservation, reproduction and scope limits

[Preservation and trace verification](trace_verification.json) compares all **393 initially snapshotted protected files** from the baseline, historical audits and original independent-audit directory. No original protected file changed or disappeared; **100/100 locked manifest hashes still match**. Existing CAD assets, dependencies/manifests and original generated scenario reports were not regenerated in the real workspace. A [pre-implementation checkpoint](pre_implementation_checkpoint.zip) and [before hashes](preservation_before.json) are retained. Current source hashes and review diff accompany the evidence.

From the workspace root:

```powershell
$env:PYTHONDONTWRITEBYTECODE='1'
# Use a new trace directory if retaining another run's samples.
$env:P0A_TRACE_DIR='simulation/reports/remediation/P0-A/<new-run>/after_traces'
python -m unittest discover -s simulation/tests -p test_remediation_p0_a.py -v
# This wrapper requires a new destination and isolates all generated assets.
python simulation/tests/run_p0_a_verification.py --artifacts-dir simulation/reports/remediation/P0-A/<new-run>/broad
```

Python 3.12.1, NumPy 2.2.6 and SciPy 1.15.3 were used; no dependencies were added. Do not rerun original audit scripts that write into the original evidence directory. The independent analyzer is `simulation/tests/analyze_p0_a_evidence.py`; it reads this run's before snapshot and traces and writes new analysis only under its P0-A run directory.

**Remaining/blocked acceptance:** exact deadlines, independent MCU/watchdog scheduling, reset/boot/live-cause recovery authority, sensor-only control, 11.5 V cutoff, stationary-cleaning and wet/profile restrictions, complete telemetry validation, realistic relay/current/rail/fluid/coast models, CAD/lift/native fidelity, broader UI freshness and durable integration remain in later milestones. The known stationary-cleaning bug can still change soil during the post-stop observation; powered outputs stopping is not a claim that that process model is repaired. The background clock still depends on Python execution; blocking work/MCU hangs are not solved by P0-A. Physical relay release, transients, power-cut coast, residual drip and all EC01 physical release gates remain unmeasured and blocked pending separately approved bench work.

The two remediation documents now record P0-A implementation/evidence and leave every later milestone Not started. Stop here for review; no P0-B or hardware work is authorized by this result.
