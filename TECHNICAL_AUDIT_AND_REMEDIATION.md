# SolarSweeper technical audit and remediation

## Starting revision and measured baseline

The review branch starts at GitHub main commit [7ada8ab76a7aa37429a91c46c2b601295a9cbdff](https://github.com/DyausG/SolarSweeper-Simulation/commit/7ada8ab76a7aa37429a91c46c2b601295a9cbdff). This includes the C++ bridge and the later photo overlay, MuJoCo camera and controller changes. The clean local main ref started at 545f42c6a8ddedfe141bece707f7eb787d509f55. An archive of 7ada8ab supplied the before screenshot and rerunnable baseline. The work happened on `review/simulation-stabilization-ui-overhaul`. Local main was left at its original commit.

The interrupted work left four committed changes and uncommitted audit drafts. I reopened the inherited interface in Edge and verified Ready, Start and Pause. I kept the perception correction (`3320f2a`), orchestration and stop changes (`7e6032e`), camera separation (`e0e86af`) and browser exercises (`2b7e104`). The resumed commits correct watchdog recovery (`bf98a1a`), distinguish broker publication from native acknowledgment (`0d4568c`), implement the viewport-first workbench (`a9e6b59`) and fix disconnected feedback at startup and during a run (`82a1e33`).

The starting headless run passed 19 of 21 scenarios. A03 was still cleaning at its limit and had wetted A and C. B01 was also still cleaning at its limit. The archived UI was opened in Edge and all 21 cases were selected and started through the buttons. In the 60-second observation window, several long cases were still traversing. E01 produced a controller RAIL fault while the page still displayed IDLE. The native lifecycle and old UI gave another way to present Idle without a verified active run. The Windows host cannot reproduce the full native deployment. The portable scenario runs showed successful clean-panel abstentions and intended fault stops, alongside the two reproducible perception regressions.

A code-only Graphify extraction on the starting paths found 604 nodes and 1,833 directed relationships across 39 source files. The main boundaries are the scenario stack builder, the physics and environment, Pico SIL and the edge daemon, the orchestrator, and the browser. The audit traced these paths in source and exercised them through CLI, HTTP and the browser.

| What existed | Verified status |
| --- | --- |
| EC01 Python plant, encoder/sensor model, Pico SIL, COBS/CRC, heuristic RGB inference, environment update and stop logic | Functional in-process. Verified 21 cases after correction. Dust removal, delivered water, travel and electrical values are simulation outputs. |
| WebGL scene and brush wipe | Functional mesh-based visualization. The wipe is a presentation of the simulated visited grid. Synthetic truth, rendered RGB and controller observations remain separate. |
| P0-A stop/settling behavior | Existing wire-identity, cutoff, stale-telemetry and continued-plant-step tests were retained. This review provides software verification. The previous independent sign-off remains a separate activity. |
| In-process MQTT and SQLite | Functional local message flow and jobs. F01 writes a run-local cache during outage and replays after recovery. The companion fleet rows outside F03 are illustrative fixtures. |
| External C++ / SIM2 / Pico PTY / MQTT | Integration source exists. The POSIX PTY and external binary/model combination are required for an end-to-end run. The native command display is conservative about evidence. |
| MuJoCo | Optional offscreen camera. The EC01 dynamics still run through the existing Python plant. Camera rendering is distinct from simulation-engine migration. |
| Final physical mechanism and teammate dashboard | The approved frame-guided design is a different profile. The external React deployment is a separate project. The workbench links only to its local telemetry. |

## Root causes and changes

- **Incorrect maintenance under glare and heavy dust.** The latest vision change applied an achromatic photo cue to the procedural renderer. Neutral dust and glare fringes became target regions, leading to out-of-zone doses and another pass. The cue now runs only for photo inputs. Procedural RGB retains calibrated brown-deposit segmentation. Heuristic latency now displays measured host processing time instead of a hard-coded board-specific floor.
- **Motion progression without evidence.** Previously, a MOVE reply could be ignored and READY_HOMED interpreted as arrival at an uncommanded target. Transitions now require matching command replies and unresolved motion or dose enter controlled inhibition. Reinspection respects abstention, dry/wet eligibility, reserve and pass budget.
- **Misleading Idle and startup state.** The original UI started from an IDLE label and quietly lost state on aborted polls. Controller failures could return HTTP success while that label persisted. The archived Python test reproduced the mismatch on E01. Native launches had another independent path: fallback to the Python placeholder, reused controller sessions and optimistic MQTT status promotion. The workbench now distinguishes link state, scenario phase and controller state. Native commands use a fixed world, fresh status and explicit identity; a broker or generic state label grants no output-off confirmation.
- **D02 and F03 did less than advertised.** D02 originally injected a leak before the first dose. It now starts a nearby Zone B dose and faults during delivery, with a test requiring flow before the shutdown. F03 had a single visual run and a sequential headless throughput loop. It now advances 50 independent nodes on one virtual clock and waits for their actual modeled inhibition and settling.
- **Watchdog reboots prevented recovery.** E03's scheduled firmware hang remained asserted after the Pico rebooted. Every subsequent watchdog period opened the chain again, advancing the boot identity and invalidating the identity-bound settling observation. The recovery window repeatedly closed while the browser tried to load the next case. The extended regression stepped the archived Pico for 2.3 seconds and saw boot ID 10 where 2 was expected. The one-shot injection now clears on reboot. The correct `WATCHDOG_RESET` latch and K1 inhibition persist. The same test passes at boot 2, and Edge can load E04 after E03 settles.
- **Conflicting commands and leaked presentation state.** The server owns permissions under the same lock as world transitions. It rejects duplicates, stale-world mutations, invalid payloads and changes during an active run. Reset creates a fresh stack and clears panel selection and manual injections. Replayed telemetry and recorded jobs remain accessible. A single scheduler drives timed host faults in both Python entry points.
- **Unresponsive browser, disconnected controls and stale imagery.** The old page hid speed, fault, event and fleet widgets present in code or API and linked to a presumed server on port 3000. The new workbench restores the live controls and uses the local routes. The renderer uses a resizable viewport, explicit orbit and zoom and on-demand drawing. Wall-clock camera refresh stays separate from the inspection frame. The diagnostic overlay displays a matching inspection timestamp and world.
- **Native isolation and status authority.** Native resources now use per-process socket, PTY and cache paths with cleanup. The launcher validates the binary and blocks scenario options whose host events the external bridge lacks. Generic native states cannot promote stop lifecycle. Independent acceptance of native stop/settling still requires correlated controller evidence.

## Scenarios

The Python cases use the same seeded stack and timeline in the CLI and the interactive server. Typical cycles home, inspect, perform eligible dosing and/or outward and return passes, reinspect, park and disarm. Faults preempt the cycle. Clean and unusable images are expected to complete without a cleaning pass.

| Case | Initial condition and verified behavior |
| --- | --- |
| A01 | Pristine panel. Home, inspect, park and disarm. Zero passes and water. |
| A02 | Uniform 0.25 dust. One dry outward/return pass and reinspection. No water. |
| A03 | Heavy dust and localized Zone B deposit. B-only dose, one pass and completed reinspection. Starting revision dosed all three zones and ran past the time budget. |
| A04 | Heavy crust plus A/C deposits. Targeted dosing, two passes and bounded completion. |
| B01 | Dust with diagonal glare. Dry clean and reinspection. Starting revision generated false wet targets. |
| B02 | Clean panel with a tree shadow. Home, inspect, park. Zero passes and water. |
| B03 | Occluded lens with dust beyond it. Inspection reports occlusion and withholds cleaning. The run parks and logs the reason. |
| C01 | Rail obstruction at 600 mm. Driver fault during traverse before completion. |
| C02 | Three teeth of simulated slip at 400 mm. Belt skew fault and inhibition. |
| C03 | Roller jams at 12 s during a dry pass. ROLLER_JAM cuts actuator permission. |
| C04 | HOME_L open at initialization. LIMIT inhibits homing and position stays near the starting point. Start may return a controller rejection. |
| D01 | 201.5 mL reservoir with Zone B deposit. Float threshold stops dosing near 200 mL and the dry pass completes. |
| D02 | Zone B flow has started when leak occurs. LEAK latches and pump output cuts. The older case faulted before dosing. |
| D03 | Zone A emitters are clogged. Bounded repeat and two passes. No Zone A flow and localized residue remains. |
| E01 | Weak battery under load. Protected rail trips and the run reports RAIL. No successful maintenance cycle. |
| E02 | Host freezes for 350 ms at 14 s. Pico lease expires and stops the virtual plant. |
| E03 | Firmware heartbeat stalls at 12 s. Watchdog drops K1, resets boot identity once and latches WATCHDOG_RESET. The virtual world settles and scenario switching becomes available. |
| E04 | Virtual serial sends corrupted frames. CRC rejects bad frames, retransmission succeeds and the dry cycle completes. |
| F01 | MQTT outage from 10 to 22 s. Local control continues, telemetry caches and replays, then the job completes. |
| F02 | Scheduled supervisory emergency stop at 14 s. Host requests inhibition and matching serial evidence confirms outputs off. Modeled settling is sampled separately. |
| F03 | Five-second, 50-node lockstep workload plus shutdown and settling. Primary gantry stays intentionally idle. The workload completes based on message count, validity and modeled settling. |

## Control inventory and permissions

| Surface | Behavior |
| --- | --- |
| Scenario picker, Load, Reset and panel input | Available at ready or when a terminal run is inhibited and quiet. Loading a different scenario or pressing Reset creates a new world identity. All seven existing panel inputs remain available in the Python mode. |
| Start, Pause, Resume, Stop and Emergency stop | Start only from ready. Active runs can pause or request controlled stop. Paused runs can resume or request either stop. The virtual clock advances through inhibition and settling when stopped from pause. Emergency stop retains priority. A fault or emergency stop prevents a normal restart until the world is settled and reset. |
| Speed | 0.5×, 1×, 2×, 5× and 20× in Python mode. The clock uses fractional ticks and observed rate depends on host load. Native PTY mode uses its own realtime clock. |
| Viewport | Isometric, Top, Side and Follow head, pointer orbit, scroll/keyboard zoom, Frame, grid and surface visibility, orientation triad and shortcut help. The Camera tool offers Live and a frame-paired Python inspection view. Native video and detections use independent clocks. |
| Faults | Rail obstruction, belt slip, roller jam, low reservoir, leak, watchdog hang, serial noise and toggled MQTT outage. Python ready/running single-node worlds accept them. Reset clears manual injections. Faults built into a scenario recur when it runs again. |
| Diagnostics, events, telemetry and fleet | Configuration, scalar plant diagnostics, event log, job history, raw loopback telemetry, and live F03 fleet evidence. Illustrative fleet rows are labeled. No freeform manual actuator controls were available in the original workbench. |
| Loading, disconnected and native | Loading blocks ordinary mutations. Stale state disables normal operations and expires stop evidence. A previously available emergency request can still be sent if the link recovers. Native mode makes unsupported controls unavailable and requires native session restart for profile changes and recovery. |

### Interaction matrix

This table covers Python-mode mutations. The backend validates the same permissions under the world lock. Speed changes use the single virtual clock. View controls stay available locally.

| State | Available operations |
| --- | --- |
| Ready | Start, load, reset, panel selection, emergency stop and speed. Single-node worlds also accept fault injection. |
| Running | Pause, controlled stop, emergency stop and speed. Single-node worlds also accept fault injection. |
| Paused | Resume, controlled stop, emergency stop and speed. A stop advances the virtual plant until it can supply evidence. |
| Starting or loading | Ordinary mutations wait for the pending command and a refreshed snapshot. Emergency requests have priority when the last current state permits them. |
| Stopping | Speed and emergency escalation where a prior emergency request is still absent. |
| Completed, stopped or faulted | Speed and emergency stop. Reset and load become available after modeled inhibition and settling. |
| Emergency-stopped | Speed. Reset and load become available after modeled inhibition and settling. |
| Recovering | Reset or Load creates a fresh world, then Start initiates its normal homing sequence. |
| Disconnected | Viewing controls and emergency delivery attempt when previously eligible. Ordinary mutations and affirmative stop evidence expire. |

The selected **Scene & Instruments** design gives World or Camera the full width. A flat instrument band presents observed controller transitions, traverse history, maintenance progress and independent stop evidence. Plant, Faults, Events and Fleet open in a contextual inspector. I evaluated the two alternatives against screen use, workflow and current data contracts. The [three rendered studies and the Fusion, Isaac Sim, Foxglove, WinCC and Linear references](docs/review/DESIGN_REVIEW.md) are in the review directory.

## Verification and review evidence

- **Headless** ran all 21 scenarios with their actual scenario assertions. Baseline 19/21, review 21/21. [Per-scenario comparison](docs/review/evidence/scenario-comparison.csv) · [Final headless measurements](docs/review/evidence/headless-results.json)
- **Python** discovered 56 tests on Windows with 49 passed and seven native prerequisites skipped. The full Python path, MuJoCo camera smoke, baseline checks, serialization and stop tests passed. The archived branch also reproduced both wet-target regressions and an unconfirmed MOVE progression defect. [Test run record](docs/review/evidence/validation.md)
- **JavaScript** passed 15 dashboard freshness tests and two historical watchdog/session replay probes. Current HTTP responses cannot extend an old serial or plant sample.
- **Edge with Playwright** observed each scenario via the real run toolbar. Outcomes, transitions, wet zones, events and fleet results are recorded in the JSON. The suite also exercises invalid commands, reload/reset, concurrent starts, virtual fault recovery, network interruption and rendering at three window sizes. [Browser outcomes and errors](docs/review/evidence/browser-results.json) · [Screenshot index](docs/review/screenshots/README.md)

## Mechanical scope and residual limitations

The visual and dynamic profile is HW-V1-A/EC01. Its independent rails, synchronized belt/shaft drive, 1,200 mm travel and three wet zones belong to EC01. The assembly renders supplied alongside the SolidWorks files in `solar-cleaning-mechanism-2.snapshot.1` show a maintenance assembly spanning a tilted panel and guided along its perimeter. The platform wheels use the reinforced frame and the roller contacts the glass. Its wheel contact, panel inclination and installed motion and fluid geometry have no validated counterpart in this EC01 model. The locked EC01 baseline, CAD assets and historical verification reports had a clean Git diff against the starting revision. Testing used virtual equipment.

Windows has no installed WSL distribution. The native C++ daemon, ONNX end-to-end parity, causal stop acknowledgment and the full Linux suite remain separate acceptance items. F03 stresses the simulated local stack. Broker or real-device fleet throughput needs a separate test. F01 exercises an outage within a run, with no claim of survival after process restart. Photo presets demonstrate image/heuristic interaction. Their impact on the underlying procedural soil and modeled removal needs calibration before quantitative use. The external production dashboard and final-design virtual/physical matching remain outside this release.

The historical import verifier stops on a manifest hash mismatch for `simulation/cad_assets/export_cad.py` in both the untouched starting archive and this review. The file is identical across those revisions. The EC01 package checks, protected-path Git comparison and separate Markdown link check passed.

## Reproduce

    python -m pip install -r requirements.txt paho-mqtt mujoco
    python simulation/run_simulation.py --serve --host 127.0.0.1 --port 8080
    python simulation/run_simulation.py --scenario SCN-A03
    python simulation/run_simulation.py --run-all-scenarios --report-dir .artifacts/scenarios
    python -m unittest discover -s simulation/tests -v
    node --test simulation/tests/test_dashboard_stop_freshness.cjs
    node --test simulation/reports/remediation/P0-A/2026-11-21-identity-correction/review_probe.cjs
    npm install --prefix .artifacts/browser-deps playwright
    node .artifacts/browser-deps/node_modules/playwright/cli.js install chromium

With the local server running, use the following PowerShell commands for Playwright.

```powershell
$env:NODE_PATH = (Resolve-Path .artifacts/browser-deps/node_modules).Path
node simulation/tests/browser_workbench.cjs
```

`SOLAR_TEST_URL` overrides the loopback URL and `SOLAR_BROWSER_EXE` can select an existing Chromium or Edge executable. Fresh scenario and browser reports go in `.artifacts/`.
