# SolarSweeper: plain-English fix roadmap

**Status: P0-A boot/session correction implemented and tested as of 21 November 2026. Independent re-review is pending. All later phases are Not started.**

This is the team-facing companion to the [technical remediation plan](TECHNICAL_REMEDIATION_PLAN.md), prepared 16 November and updated 17 November 2026. The first bounded phase has been implemented; the remaining corrections are future work. No physical hardware work or release gate is approved.

## What you can see in the simulation today

You can see a 3D fixture assembled from exported shapes, a moving carriage and cleaning head, roller/shaft rotation, and a panel texture showing dust, stubborn dirt and water. A synthetic overhead camera image appears beside detection boxes and water-zone suggestions. Buttons start a job, request a stop and inject faults. Numerical panels show movement, power, water and faults; a fleet table and job history give a wider system view.

Those features do execute. The 3D scene is not just a prerecorded animation: changing the virtual dirt can change the camera image, which can change the planned cleaning actions.

## What happens invisibly

Python calculates movement, electrical power, sensor values, water delivery and dirt removal. Encoded messages pass between the planner and the virtual controller. A watchdog is intended to remove permission when the controller stops working. Telemetry records carry observations to the display and storage.

Several shortcuts still blur the distinction between those layers. A controller can read an exact answer from the virtual world even when its real sensor would not know it. P0-A now separates a requested stop from serial confirmation that outputs are off, and separately shows settling calculated by the virtual plant. Some measurements remain assumptions, and broader tests still check final labels more carefully than behavior.

**None of the audit findings proves that an actual physical motor, relay, encoder, pump or camera has failed.** Some findings are software bugs, some are inaccurate virtual representations, and others are physical questions that have not been measured. The work below keeps those categories separate.

## 1. Make stopping and restarting trustworthy

**Audit IDs:** H01, H02, H03, H06, H07, L03.

**(a) What is wrong and where?** The audit found that a leak, roller jam or expired command could produce a fault while ARM and K1 stayed enabled, and a terminal job label could freeze the virtual world. ARM is the controller's power-permission signal; K1 permits actuator power. P0-A corrected those stop paths and keeps the world running to expose remaining motion and energy. Timing is still wrong at boundaries: a one-millisecond water pulse can be treated as a full twenty-millisecond step. The watchdog and reset still lack the intended independent behavior.

**(b) What kind of problem is it?** These are software and virtual-hardware representation defects. They are not evidence that a real relay or watchdog has failed.

**(c) What changed, and what remains?** P0-A separates job state from continuing movement and power calculations. Leak/jam remove actuator permission; healthy command loss and DISARM turn off water/roller commands, slow down and then disable power. Stop confirmation requires fresh matching serial observations. Correct clocks/deadlines and independent operator reset are still future P0-B work.

**(d) Why does that solve it?** The system will have to show the stages of stopping instead of using a label as proof. A working controller can perform a controlled slowdown where required; hard protection can interrupt power independently. The simulated watchdog will respond to missing heartbeats even when the controller is frozen.

**(e) How are we carrying it out?** The first slice now has failing-before and passing-after tests for leaks, jams, command loss, partial/lost stop delivery and continued settling. Next, after review, address exact timing, heartbeat/reset behavior and fresh-session/reset-edge rules. Evidence from before and after each bounded change stays separate from the original audit.

**(f) What proves success so far?** P0-A raw logs continue after terminal states and show commands off, relay release, falling voltage and settling. Lost serial delivery remains unconfirmed until valid observations arrive. Tests reject unsafe copied traces. The one-millisecond pulse and old-job/reset guarantees are still future acceptance gates, not results of P0-A.

**(g) What physical checks remain?** Measure the real relay's release, voltage decay, stopping travel, watchdog/reset wiring, startup behavior and a held reset button. Passing the virtual tests does not prove a physical safe stopping distance.

## 2. Make the controller use information the robot could actually know

**Audit IDs:** H04, M01, M02, M03, L05.

**(a) What is wrong and where?** The movement code can finish a move even when the encoder is frozen at an impossible value. An encoder is a position sensor; EC01's encoder measures the drive shaft, not each carriage. Other decisions read exact virtual position, belt skew or injected fault flags. The planner sometimes advances despite failed commands, and telemetry can combine inconsistent messages.

**(b) What kind of problem is it?** These are controller-interface and message-handling defects, together with a real limitation of the selected sensing arrangement. They do not show that a physical encoder has failed.

**(c) What exactly will change?** Give the controller only legitimate sensor observations and checked messages. Require a matching response before advancing an action. P0-A checks matching, fresh, consistent stop observations only; broader message handling remains open. Keep exact virtual-world information available to the renderer and independent evaluator, not to the controller. Separately compare paired linear position sensing with calibrated camera tracking as a possible extension.

**(d) Why does that solve it?** The controller will succeed or stop based on the information its modeled hardware can actually supply. A test can still compare its estimate with true virtual motion and expose a mistake. A downstream belt slip cannot be magically detected just because the simulator knows it happened.

**(e) How will we carry it out?** Introduce observation interfaces, remove private-state reads, inject missing/bad/stale readings and strengthen message identity and size checks. For the sensing study, compare both carriage positions, differential slip, common-mode slip, uncertainty, delay, fault coverage, calibration, cost and mounting feasibility. Recommend an architecture only after that comparison.

**(f) What will prove success?** A frozen or nonsensical encoder no longer produces a falsely verified successful move. Failed or foreign responses cannot advance cleaning. If EC01 cannot observe a fault, its protection gap stays explicitly open. The proposed sensing study produces a defensible recommendation or clearly identifies the missing evidence.

**(g) What physical checks remain?** Any proposed sensor needs measured accuracy, delay, failure behavior and installation review. A camera method needs real calibration, visibility and occlusion tests. Hardware changes remain separate from locked EC01 and require engineering approval; this plan selects no sensor part and authorizes no installation.

## 3. Correct cleaning, water and battery behavior

**Audit IDs:** H05, H08, H12, M09, M10, M11, M12.

**(a) What is wrong and where?** A head that is completely stationary and not rotating can remove about 95% of the dust underneath it in ten seconds. A water pulse can remain active after motion begins. The controller permits operation below EC01's protected-battery minimum of 11.5 V. The movement calculation reports an acceleration limit but can jump straight to the requested speed. Force, sensor, pump and electrical calculations also contain simplified assumptions.

**(b) What kind of problem is it?** This combines simulator bugs with unmeasured physical assumptions. It does not prove a physical brush, battery or pump has failed.

**(c) What exactly will change?** Make mechanical cleaning require the relevant movement, rotation and contact. Separate passive wiping during travel from powered brushing and soaking. Enforce stationary dosing, profile/calibration permission and the battery limit. Integrate acceleration correctly. Later distinguish water in the tank, tubes, panel and waste, and improve the declared mechanics and sensor models.

**(d) Why does that solve it?** Dirt removal and water use will follow actions that actually occur in the model. A stopped brush cannot keep mechanically cleaning forever. Limits will come from the locked design rather than convenient literals, and stored water or energy will not disappear merely because an output is off.

**(e) How are we carrying it out?** P0-A now integrates bounded acceleration and checks movement in both directions and reversal. No-motion/no-flow cleaning, lifted contact, invalid/moving dose and low-battery rules remain future work. Then check baseline equations and water accounting, introduce realistic observation timing and fit physical parameters only when measurements are available. Soil can still change after a stop because the stationary-cleaning bug remains open.

**(f) What will prove success?** The stationary head leaves contamination unchanged in the no-flow test. Translating, spinning and lifted control cases behave differently for documented reasons. An incompatible move cannot keep dosing. Low-voltage operation is inhibited, physical speed changes match the reported acceleration, and water accounting identifies deposition, waste and line inventory separately.

**(g) What physical checks remain?** Measure contact force and clearance, torque-speed and coast behavior, current limiting, battery sag, pump prime and installed flow, blocked lines, residual dripping and siphoning. Model coefficients remain hypotheses until those checks support them.

## 4. Make passing tests and displayed measurements mean what they say

**Audit IDs:** H09, M06, M14, M15.

**(a) What is wrong and where?** Some scenario tests accept the expected fault name while ignoring energized outputs or continued motion. The telemetry checker can accept values forbidden by the locked schema—a schema is the rulebook for a data record. A dirt-based formula is labeled IEC performance ratio even though it has no PV energy or irradiance inputs. Slow image processing and retries do not consume simulated control time properly.

**(b) What kind of problem is it?** These are test, data-contract, scheduling and presentation defects. Actual Pi speed and actual PV performance are separate questions needing measurements.

**(c) What exactly will change?** Validate complete records, use a separate explicitly synthetic cleaning-data schema, strengthen tests with dangerous counterexamples, make delays affect the independent control timeline and rename the dirt score to a synthetic soiling performance index.

**(d) Why does that solve it?** Green results will correspond to stated behavior, not merely reassuring labels. The system will stop claiming that it knows measurements it never received or calculated.

**(e) How will we carry it out?** Preserve the original audit. Add tests that deliberately contain unsafe motion, power or wrong messages and prove those tests reject them. Then repair each contract and evaluator. Keep simulation delay, current-computer wall time and actual Pi measurements separate.

**(f) What will prove success?** Unsafe copied outcomes fail. Invalid records are rejected or quarantined. A slow vision/storage operation can cause the independently advancing command lease to expire. A claimed multi-pass case actually requires a second pass. The dashboard, stored data and reports use the same honest metric name.

**(g) What physical checks remain?** Real Pi timing requires the intended Pi model, camera/workload and memory/temperature measurements. A real PV performance ratio requires justified energy/yield and irradiance information. Until then those claims stay unavailable.

## 5. Make the 3D mechanism and native physics agree

**Audit IDs:** H10, H11, M04, M05, L04.

**(a) What is wrong and where?** The supposed lift lowers the roller axis from 24 mm to 14 mm; a 10 mm lift should put it at 34 mm. Three combined STL assemblies fail an independent solid-boundary check even though the exporter says all are watertight. The stationary motor body rotates with the shaft. MuJoCo infers very different moving masses, and its shaft does not follow the carriage.

**(b) What kind of problem is it?** These are geometry/export, visualization and virtual-physics problems. A loadable scene is not proof of faithful mechanics. The URDF's import-path issue is not proof that its XML is invalid.

**(c) What exactly will change?** Correct transforms and component grouping, repair invalid solid boundaries, define explicit assumed masses and limits, and establish shaft/carriage movement. Then integrate MuJoCo through the same controller interfaces used by the lightweight simulator.

**(d) Why does that solve it?** The picture, sensor observations and physical calculations will describe the same modeled mechanism. A motor-target animation will no longer be mistaken for a complete native control loop.

**(e) How will we carry it out?** Use MuJoCo first. Verify imports, geometry, nominal/end/lift poses, masses, limits and shaft coupling. Add the plant adapter, then progressively integrate sensor observations, actuator/controller behavior, contact, cleaning, camera rendering and scenario execution. Keep Webots and other engine claims at their separately verified level.

**(f) What will prove success?** The lift visibly raises the roller; the motor stays fixed while the shaft rotates. Geometry passes independent checks. The native model uses the declared assumed masses, obeys the transmission and runs scenarios through sensor-only control. Differences between engines have stated tolerances and causes.

**(g) What physical checks remain?** Measure actual part fit, mass, inertia, clearance, deflection and contact. A corrected 3D surrogate is not a manufacturing release, physical validation or compiled RP2040 firmware SIL.

## 6. Make vision handle uncertainty and zone boundaries

**Audit IDs:** M13.

**(a) What is wrong and where?** Vision uses color rules tuned to the synthetic image. A patch spanning two water zones can be assigned to only one by its center. The camera area is known from the renderer, while real mounting/crop/distortion needs calibration. Lens detection does not implement the claimed temporal check.

**(b) What kind of problem is it?** These are perception and calibration limitations. The audit found that vision really does process image pixels; it did not find scenario-ID cheating or prove a physical camera fault.

**(c) What exactly will change?** Map the full patch footprint into all relevant zones and the allowed cleaning area. Make transforms and uncertainty explicit, respect abstention at every inspection and test unfamiliar images and lighting.

**(d) Why does that solve it?** A detection can lead to a justified action—or an explicit refusal to act—rather than overconfident spraying based on an incomplete region.

**(e) How will we carry it out?** Add cross-zone and edge examples, correct mapping, test glare/occlusion/mounting perturbations and evaluate independent imagery. When native rendering changes the image appearance, repeat vision validation rather than assuming the old color thresholds remain valid.

**(f) What will prove success?** Cross-zone patches map to the relevant zones. Occluded or uncertain inspections abstain without starting another dose. Held-out images show the limits of the method instead of only reproducing the original scenarios.

**(g) What physical checks remain?** Calibrate the actual mounted camera, confirm both required regions remain visible, and test real panel images, glare, shadows, distortion, vibration and obstruction. Any camera-based safety-sensing proposal needs its own measured latency and fault-coverage case.

## 7. Make storage, cloud behavior and dashboard feedback honest

**Audit IDs:** M07, M08, M16, L01, L02, L06.

**(a) What is wrong and where?** Cached records are not recovered by a new daemon after restart. The current “MQTT” broker is a local callback mechanism, and companion fleet rows are fixed examples. The supposed stress test runs nodes sequentially. The documented serve command can run a headless job instead. Old dashboard values can look current after communication fails, and some buffers/path/error checks are weak.

**(b) What kind of problem is it?** These are integration, reliability, testing and presentation defects. They do not demonstrate failure of a real network or fleet.

**(c) What exactly will change?** Use a durable SQLite telemetry queue and duplicate-resistant ingestion; add an optional real local Mosquitto profile, bounded buffers, true concurrent producers and corrected CLI/API/path handling. The P0-A review correction gives the stop and settling messages a half-second expiry without new evidence. The fleet table can fail while stop updates continue. General dashboard freshness and fallback work remain open.

**(d) Why does that solve it?** Records can survive interruption, slow cloud consumers cannot block safety, and the user can distinguish measured integration from a local demonstration or static example.

**(e) How will we carry it out?** Repair local persistence and interfaces first. Add real TCP and MQTT tests with restart/disconnect cases. Run fifty simultaneous 10 Hz producers through shared broker/database ingestion, measure the outcome and then display actual fleet state. Add freshness and fallback behavior without rebuilding the whole UI.

**(f) What will prove success?** Pending telemetry survives restart without duplicate logical records; actuator commands are never replayed from history. Broker loss does not stop the safety clock. The serve command opens the requested server, invalid requests fail clearly, values become visibly stale after 500 ms, and concurrent workload results include delivery, latency and resource measurements.

**(g) What physical checks remain?** Actual wireless behavior, deployment reliability and Pi resources require testing on the intended equipment. A local broker test does not prove a remote deployment's performance or authorize physical control.

## Sequential roadmap

P0-A is **Implemented; awaiting review**. All eleven later phases are **Not started**. Work proceeds one bounded milestone at a time, with evidence and review between them.

| Order | Milestone | Status | What the team should expect |
|---|---|---|---|
| 1 | P0-A — Stop authority and continued settling | Implemented; awaiting review | Stop paths corrected; world continues; serial output confirmation and synthetic settling are separate. Evidence below. |
| 2 | P0-B — Time, lease, watchdog and reset authority | Not started | Precise action durations and independent heartbeat/reset protection. |
| 3 | P0-C — Sensor-only control | Not started | Decisions depend on available observations; sensing limitations become visible. |
| 4 | P0-D — Battery, dosing and cleaning invariants | Not started | Correct operating permission and no fictitious stationary cleaning. |
| 5 | P1-A — Complete wire and telemetry contracts | Not started | Consistent, checked messages and honest data records. |
| 6 | P1-B — Independent acceptance and truthful UI/API | Not started | Stronger tests, clear stop/freshness/error feedback and corrected commands. |
| 7 | P1-C — Export parity and native adapter foundation | Not started | Correct lifted geometry, masses/transmission and a tested MuJoCo adapter foundation. |
| 8 | P1-D — Durable local integration | Not started | Restart-safe telemetry and an optional real local broker path. |
| 9 | P2-A — Reduced-model calibration and sensing study | Not started | Better-supported models and a reviewed comparison of sensing alternatives. |
| 10 | P2-B — Progressive full MuJoCo integration | Not started | Native sensor/controller/contact/cleaning/rendering/scenario integration, with limitations stated. |
| 11 | P2-C — Real concurrent fleet | Not started | Fifty simultaneous producers tested through shared ingestion and storage. |
| 12 | P2-D — Target-Pi timing and physical correlation | Not started | Actual equipment measurements where authorized and available; remaining holds stay explicit. |

The sensing study compares independent paired linear sensing with calibrated camera tracking before recommending an architecture. It does not select parts, install sensors or amend EC01. Both methods must be considered for common-mode and differential slip, measurement accuracy, latency, fault coverage, calibration, cost and installation feasibility.

## What to expect in the final demonstration

The demo should identify which backend and profile are running and which values are synthetic, assumed or observed. It should show boot/reset permission and homing, inspection, dry cleaning or stationary bounded dosing followed by cleaning, reinspection and a justified outcome. It should be allowed to abstain or report incomplete cleaning rather than always force a successful ending.

When a fault occurs, the display should keep showing what happens: requested stop, acknowledged output changes, relay state, falling rails, remaining motion or flow, and eventual settling. If communication is lost, an unconfirmed stop should look unconfirmed. A wrong or missing sensor should not be disguised by reading the answer from the virtual world.

The 3D head should lift upward and fixed parts should stay fixed. MuJoCo should execute through the real modeled control path only after its stages pass. Durable telemetry, real MQTT and live concurrent fleet behavior should appear only when their own evidence exists.

This is a correctness and evidence improvement, not a promise of a more attractive frontend. The final demo still does not approve contact with an unidentified PV module, validate a physical safe stopping distance, release the locked hardware gates or establish compiled RP2040 firmware equivalence.

## Implemented first slice and review stop

**P0-A is ready for review.** The [plain-English result](../../reports/remediation/P0-A/2026-11-17-run1/PLAIN_ENGLISH_REPORT.md) and [technical evidence](../../reports/remediation/P0-A/2026-11-17-run1/TECHNICAL_REPORT.md) describe exactly what changed and what remains open.

The first review showed that old stop messages could look current and that a fleet error could hide a pending stop. The next review showed that the same problem could return after a controller reboot or session change. The display now checks the source and order of the readings as well as their age. The latest browser check showed the stop becoming unconfirmed after reboot, staying stale during replay, and recovering with fresh evidence. All 17 dashboard checks and 25 isolated simulator tests passed. Fleet failures and precise timing were checked in JavaScript. After a dashboard server restart, reload the page to receive readings from the new server. [Browser observations](../../reports/remediation/P0-A/2026-11-21-identity-correction/browser_observations.md)

The initial 12 test methods produced 15 assertion failures including subtests. After the correction, all 20 focused methods and all 25 complete-suite methods pass. The latter includes the original 21 scenarios and ran in a disposable copy. An independent checker passes 24 raw stop traces and rejects unsafe mutations; samples continue at least two seconds after the applied terminal state.

In this configured simulation, a controlled stop from 25 mm/s travels about 3.13 mm in either direction, and switched power falls below 1 V in 460 ms after inhibition. These numbers come from assumed relay, rail and coast models. They are not physical stopping measurements. Serial confirmation means the virtual controller reports outputs off; the separate settling indicator uses virtual-world motion and never claims measured physical rest.

All 393 protected files remained unchanged and all 100 locked baseline manifest entries still match. Original audit evidence and generated CAD assets were preserved. No hardware was connected or actuated, and no dependency was added.

Stop here for review. Exact timing, watchdog/reset, sensor-only control, battery/dosing/cleaning rules, CAD/native work, sensing selection, calibration, real broker/storage and fleet work remain outside this slice. No later milestone is complete. Actual physical behavior and the sensing comparison remain unknown; software tests cannot supply measurements that have not been taken.
