# SolarSweeper Simulation

SolarSweeper is a local, software-in-the-loop simulator for an automated solar panel cleaner. The runnable reference is the locked **HW-V1-A/EC01 gantry**. It exercises homing, image-based inspection, targeted wetting, brush traversal, reinspection and stop handling under nominal and fault conditions. The **Option A crawler** is the separate mechanical profile planned for the final integration.

[![Recorded example frames from the EC01 demonstration](simulation/demo/integration-preview/contact_sheet.jpg)](simulation/demo/integration-preview/README.md)

- [Download the 88-second mentor demonstration](https://github.com/DyausG/SolarSweeper-Simulation/releases/tag/ec01-demo-v1) (private repository access required).
- [MP4 in this checkout](simulation/demo/integration-preview/SolarSweeper_Simulation_Demo.mp4) Â· [Video reproduction and timing](simulation/demo/integration-preview/README.md) Â· [Current status and roadmap](STATUS.md)

## Run the interactive simulator

Use Python 3.12 and a WebGL-capable browser. Node.js 22 or newer is used for dashboard regression tests. GitHub authentication is needed for the initial clone. No hardware, external broker, model weights, teammate checkout or credentials are needed to run the simulator.

```powershell
git clone https://github.com/DyausG/SolarSweeper-Simulation.git
cd SolarSweeper-Simulation
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe simulation/run_simulation.py --serve --host 127.0.0.1 --port 8080
```

On macOS or Linux, create the environment with `python3.12 -m venv .venv` and run the same Python commands with `.venv/bin/python`. See the [verification record](docs/VERIFICATION.md) for the platforms actually exercised.

Open [localhost:8080](http://127.0.0.1:8080/). Use **Start** to run the default SCN-A03 scenario, or select and load a different scenario in the dashboard. The page provides CAD, telemetry, soil and water visualizations, scenario controls, and a simulated emergency stop. Serve on loopback. The development HTTP server has no authentication.

## Architecture

```mermaid
flowchart LR
    CAD["Locked EC01 baseline and CAD"] --> Plant["Gantry physics and synthetic sensors / actuators"]
    Plant <--> World["Panel environment, soil and water"]
    World --> Camera["Orthographic synthetic RGB camera"]
    Camera --> Vision["Built-in pixel heuristics"]
    Vision --> Edge["Python edge state machine"]
    Edge <-->|Virtual serial, EC01 framing| SIL["Python Pico software-in-the-loop"]
    SIL <--> Plant
    Edge --> Backend["In-process MQTT, SQLite, HTTP"]
    Plant --> Backend
    Backend <-->|HTTP and polling| Dashboard["Local WebGL dashboard"]
```

The local dashboard exposes requested stop, serial-confirmed output status and synthetic settling as separate indicators. EC01 firmware behavior is represented by the virtual controller. Cleaning performance, camera geometry and physical stopping behavior are simulation outputs.

## Scenarios and tests

Use the virtual environmentâ€™s interpreter for the `python` commands below. Run from the repository root.

```text
python simulation/run_simulation.py --list-scenarios
python simulation/run_simulation.py --scenario SCN-A03
python simulation/tests/run_p0_a_verification.py --artifacts-dir simulation/reports/remediation/local-p0a-01
node --test simulation/tests/test_dashboard_stop_freshness.cjs
node --test simulation/reports/remediation/P0-A/2026-11-21-identity-correction/review_probe.cjs
python tools/verify_import.py
```

The isolated Python runner covers the 21 scenario subcases and the P0-A suite. Use a new artifact-directory name for subsequent runs. Run `python simulation/run_simulation.py --run-all-scenarios` or `--export-cad` in a scratch checkout when you need regenerated reports or CAD. Those modes write to paths holding tracked artifacts.

## Reproduce the mentor video

Install `requirements-demo.txt` into the same environment and render into a separate directory to preserve the checked-in MP4.

```text
python -m pip install -r requirements-demo.txt
python simulation/demo/integration-preview/render_preview.py --output .artifacts/reproduced-demo.mp4
```

See [render and decode instructions](simulation/demo/integration-preview/README.md) for the deterministic state capture, a full decode command, the original decoder results, and the optional offline model probe. The published MP4 includes edits and illustrative camera/mount graphics. The independent renderer uses captured EC01 states and synthetic images.

## Repository map

| Path | Contents |
|---|---|
| [simulation/sim](simulation/sim), [simulation/edge](simulation/edge), [simulation/cloud](simulation/cloud) | Gantry plant, virtual controller, synthetic vision, local backend and WebGL UI |
| [simulation/cad_assets](simulation/cad_assets) | Meshes, scene manifest, CAD exporter, URDF, MJCF and Webots inputs |
| [design-baseline/hardware-v1](design-baseline/hardware-v1) | Locked HW-V1-A/EC01 release and verification manifest |
| [simulation/tests](simulation/tests), [simulation/reports](simulation/reports) | Scenarios and regressions, original audit, P0-A implementation, reviews and corrections |
| [simulation/plans](simulation/plans), [docs](docs) | Planning, dependency pins, import provenance and clean-clone verification |
| [simulation/demo/integration-preview](simulation/demo/integration-preview) | Mentor video, representative frames, generator, evidence and model probe |

## Development and access

- [Simulator architecture and scenario catalogue](simulation/README.md) Â· [Independent audit](simulation/reports/independent-audit-2026-11-16/INDEPENDENT_AUDIT.md)
- [Technical remediation plan](simulation/plans/independent-audit-remediation/TECHNICAL_REMEDIATION_PLAN.md) Â· [Plain-English remediation roadmap](simulation/plans/independent-audit-remediation/PLAIN_ENGLISH_FIX_ROADMAP.md)
- [Technical integration plan](simulation/plans/integrated-simulation/SIMULATION_INTEGRATION_TECHNICAL_PLAN.md) Â· [Plain-English integration plan](simulation/plans/integrated-simulation/SIMULATION_INTEGRATION_PLAIN_ENGLISH_PLAN.md)
- [External dependency pins and licensing](docs/EXTERNAL_DEPENDENCIES.md) Â· [Import scope and preservation](docs/PROVENANCE.md)

The production React dashboard, C++ daemon and trained models remain outside the runnable stack. The realistic camera and crawler physics are planned work. P0-A awaits independent re-review. P0-B is unstarted.

The owner can grant teammate or mentor access in **Settings â†’ Collaborators â†’ Add people**. Invite their GitHub account and have them accept. Personal private repositories grant collaborators write access, so confirm that role is suitable before inviting someone who only needs to watch the video. [GitHub collaborator instructions](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/repository-access-and-collaboration/inviting-collaborators-to-a-personal-repository)
