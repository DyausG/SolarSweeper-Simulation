# P0-A review — PARTIAL

17 November 2026. **Withhold P0-B sign-off until the stop-display correction below is verified.** The scoped controller/plant corrections pass this review; the new dashboard confirmation can remain falsely current. No product source, plans, locked files or prior evidence were changed during review. P0-B was not implemented.

## Required correction

**R1 · P2 · Expire the new stop/settling badge and isolate it from fleet failures.** In [app.js:505](../../../../cloud/dashboard/app.js#L505), state and fleet requests share `Promise.all`; the catch at line 602 leaves previous values untouched. The new badge at line 520 consequently continues to say **“outputs off confirmed by serial”** and **“quiet for 100 ms”** after dashboard communication is lost. A failed `/api/fleet` request also hides a fresh `/api/state` response reporting EMERGENCY_STOP_PENDING and `outputs_confirmed=false`.

The [source-level JavaScript reproduction](ui_poll_probe.cjs) executes the unmodified polling function with an actual successful HTTP sample and a minimal DOM. After more than 650 ms without successful polling, both affirmative messages remain unchanged. The independent fleet-failure case does the same despite fresh pending-stop data. [Recorded result](ui_poll_result.json): required acceptance **fails**, exit 1. This is a JavaScript probe, not browser visual acceptance.

Required: give these P0-A indicators a wall-clock freshness deadline, mark confirmation/settling stale or unknown when it expires or polling fails, and update stop state independently of fleet retrieval. Test rejected, delayed and hung requests plus fresh pending data with fleet failure. Then update P0-A evidence/status and rerun relevant checks. General UI repair remains P1-B/L06; this narrowly addresses the newly introduced affirmative stop claim and EC01's 500 ms stale-display requirement in [interfaces.md:49](../../../../../design-baseline/hardware-v1/interfaces.md#L49).

## Verified scoped behavior

| Area | Review result and evidence |
|---|---|
| Cause-specific inhibition | PASS. `_raise_fault`, `_begin_stop`, `_finish_stop` and hardware permission application remove leak/jam/hard-fault ARM and enables; DISARM/lease zero fluid and roller commands before controlled stopping. Repeated STOP cannot weaken DISARM/fault. No automatic resume from FAULT_ACK alone. |
| Deceleration | PASS within the declared model. Signed speed changes are integrated, rather than overwritten. Additional interrupted-DISARM cases in both directions reject MOVE/HOME/ROLLER/WET requests and still finish despite KEEPALIVE/repeated DISARM. Stopping travel is 3.130 mm versus analytic 3.125 mm; the retained 20 ms ramp is disclosed. |
| Continued evolution | PASS for independence from terminal job labels. Full-suite cases and real TCP/background checks show advancement after normal completion and pending stops. A01 completed at 8.8 simulated seconds and reached 9.2 afterward, with inhibited outputs and decayed rails. This is not an independent hardware scheduler. |
| Serial output confirmation | PASS for the P0-A backend path. It requires matching identity/kind/opcode/sequence, coherent fresh pages, invalid reference, K1 off and zero command/enable fields. Additional wrong/missing evidence cases stay pending, and a previously valid confirmation expires after serial loss. Plant truth is not used to grant this confirmation. |
| Independent settling | PASS for the retained assumptions. A fresh checker re-read all 24 raw inhibition traces without using production settling predicates: no reactivation after inhibition, at least two seconds after applied terminal state, quiet final 100 ms and rail below 1 V within one second. Backend output confirmation explicitly leaves `physical_rest_confirmed=false`; plant settling has a separate synthetic source label. |

The [additional probes and results](review_probes.json) contain nine new adversarial conditions plus the 24-trace reanalysis; [additional raw samples](additional_raw_traces.json) are retained. The isolated [full suite](full_suite/full_suite.log) passes 25 methods, including the original 21 scenarios, in 52.745 s. [Real loopback HTTP results](http_result.json) verify HTML/JS/CSS, actual pending-to-confirmed stop responses and wall-scheduled background progression in a disposable copy. These green checks do not include or excuse R1.

Browser acceptance was attempted but **not completed**: computer use terminated because URL-policy enforcement is unsupported for the Windows browser. No bypass was attempted. The Node probe is not substituted as a browser pass.

## Preservation and limits

The current source, saved implementation diff, both plans, original audit, P0-A reports, tests, raw traces and preservation records were inspected. The supplied diff reproduces current source against its checkpoint. Both plans cover the same 34 findings and retain matching milestone statuses. [Independent preservation verification](review_integrity.json) finds all 445 snapshotted baseline/audit/P0-A evidence files unchanged, all 27 recorded implementation source files unchanged during review, the original 393 protected files unchanged, and 100/100 locked manifest entries matching. This proves byte agreement with the supplied evidence, not independent historical provenance.

No new controller/plant regression or locked-file modification was found in the exercised P0-A cases. Instantaneous relay release, exponential rail decay, drag/coast, ideal sensors and contact remain unvalidated model assumptions. Controller truth shortcuts, exact deadline errors, shared scheduling and watchdog/reset defects remain explicitly open for P0-B/P0-C. Stationary cleaning, wet permission and battery defects remain later work. A passing Python model does not release physical EC01 gates, demonstrate compiled RP2040 firmware, or validate MQTT/native-engine/Pi performance.

**Disposition:** retain the P0-A corrections, repair R1 in a bounded follow-up, refresh evidence and review again before P0-B authorization.
