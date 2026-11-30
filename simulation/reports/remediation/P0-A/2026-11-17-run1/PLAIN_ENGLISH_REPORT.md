# What changed in P0-A

**21 November 2026 · The dashboard reboot and replay correction passed its checks. Independent re-review is pending.**

The last review found that old readings could look new after a controller restart or session change. The dashboard now checks which controller session supplied the evidence and uses the order in which the simulator published its snapshots. A saved message from an earlier session cannot bring back “outputs off” or “settled.” The simulator checks for a new quiet period in the current session before showing settling. Both messages still expire after half a second without new evidence.

The live browser showed the stop as unconfirmed after a simulated watchdog reboot. Repeating an old response kept both badges stale. Fresh readings from the replacement session restored confirmation and settling. All 17 JavaScript checks and 25 simulator tests passed. If the whole dashboard server restarts, reload the page to establish a new connection for these indicators. [Technical report](TECHNICAL_REPORT.md) · [Browser observations](../2026-11-21-identity-correction/browser_observations.md)

## Earlier dashboard freshness correction, 21 November 2026

The review found that the dashboard could keep saying the outputs were confirmed off after it lost contact. A failed fleet table request could also hide a new pending stop. The stop message and the simulator's settling message now each expire within half a second without new evidence. Repeated readings leave the expiry time where it was. The fleet table can fail while the stop message keeps updating. [Independent review](../2026-11-17-review1/REVIEW.md)

The first seven dashboard tests failed before the repair. All nine final tests passed, and the 25 simulator tests passed again. In a live browser, a simulated stop showed serial confirmation and synthetic settling. Both messages became stale when the world was paused, recovered when updates resumed, and became stale again when the server stopped. Fleet failures and exact timing were checked with JavaScript tests. [Test results](../2026-11-21-review-correction/after_tests.log) · [Browser observations](../2026-11-21-review-correction/browser_observations.md)

These checks cover the stop display and its observations from the simulator. Physical stopping still needs bench evidence, and the rest of the dashboard's freshness work is a later milestone. P0-B remains unstarted. [Technical report](TECHNICAL_REPORT.md)

## Original stopping changes, 17 November 2026

The virtual robot used to be able to display a fault while its power-permission relay, K1, stayed on. Ending the job could also freeze the entire simulation, hiding what happened to motion and stored electrical energy afterward. A stop button could say EMERGENCY_STOP even if its messages never reached the virtual controller.

We corrected those specific problems. A leak or roller jam now removes actuator permission. A healthy command timeout or DISARM request first turns off water and roller commands, slows the carriage under control, then disables drive power. Repeated stop requests cannot undo a stronger fault or DISARM. The movement model now applies its acceleration limit instead of jumping straight to the requested speed.

The simulation keeps updating after a job ends, so rail voltage can fall and the mechanism can settle. The headless runner also observes this period instead of immediately declaring the scenario finished. A pending stop is not recorded as a completed job.

## What the stop display now means

- **Requested / unconfirmed:** a stop was requested, but the host does not yet have suitable controller messages proving that the outputs are off. Missing, old or foreign messages do not count.
- **Outputs off confirmed by serial:** consistent, fresh messages show the virtual controller's commands and power permission are off. This is not proof that a physical mechanism has stopped.
- **Model settling:** a separate, clearly synthetic observation checks movement, roller speed and pump flow over 100 ms. It does not represent a measurement from an actual robot.

If messages are lost, the world continues running and the command lease can expire. The screen remains unconfirmed even when the independent virtual-world trace shows that the mechanism has stopped. Reconnecting can supply the missing confirmation. An explicit debug world-pause is labeled separately from stopping.

## How we checked it

Tests were added before the repairs: the initial suite exposed 15 assertion failures, including subtests. The final focused suite passes 20 methods. A complete run in a throwaway workspace passes 25 methods, including the existing 21 scenarios, without regenerating original CAD assets or reports.

The checks cover leaks, jams, timeouts, both travel directions, hard limits, repeated requests, complete or partial message loss, bad confirmation data and reconnection. They deliberately corrupt otherwise good trace results to prove the acceptance checks reject energized outputs or continuing motion.

An additional checker reads the raw records independently. All 24 inhibition/settling traces pass, including at least two seconds after the applied terminal state. In this model, controlled stopping travels about **3.13 mm** and the switched rail falls below 1 V in **460 ms**. These numbers describe the configured virtual assumptions; they are not measurements from real hardware.

## What is still unresolved

P0-A does not repair the watchdog's detailed behavior, exact timer boundaries, automatic reset permission, hidden sensor shortcuts, low-battery threshold, stationary cleaning, water-calibration rules, mesh/lift errors or cloud persistence. For example, the separate bug that removes dirt beneath a stationary brush can still affect the soil model after a stop. Later phases remain Not started.

The real relay, wiring, motor coast, residual water drip and stopping distance still need separately approved physical tests. No hardware was connected or actuated, and the locked baseline and original audit evidence remain unchanged.

The [technical report](TECHNICAL_REPORT.md) links the code, test logs and raw records. Both [the technical plan](../../../../plans/independent-audit-remediation/TECHNICAL_REMEDIATION_PLAN.md) and [team roadmap](../../../../plans/independent-audit-remediation/PLAIN_ENGLISH_FIX_ROADMAP.md) now distinguish this completed implementation slice from future work. The next action is review of P0-A, not automatic implementation of the next phase.
