# SolarSweeper Simulation

SolarSweeper is a local software-in-the-loop simulator for photovoltaic maintenance. The runnable reference is the locked **HW-V1-A/EC01 gantry**. It exercises homing, image-based inspection, targeted wetting, brush traversal, reinspection and stop handling under nominal and fault conditions. The final frame-guided platform is a separate mechanical profile.

[Technical audit and scenario results](TECHNICAL_AUDIT_AND_REMEDIATION.md) · [Plain-English review and quick start](PLAIN_ENGLISH_REVIEW.md) · [Workbench screenshots](docs/review/screenshots/README.md)

[![Recorded example frames from the EC01 demonstration](simulation/demo/integration-preview/contact_sheet.jpg)](simulation/demo/integration-preview/README.md)

- [Download the 88-second mentor demonstration](https://github.com/DyausG/SolarSweeper-Simulation/releases/tag/ec01-demo-v1) (private repository access required).
- [MP4 in this checkout](simulation/demo/integration-preview/SolarSweeper_Simulation_Demo.mp4) Â· [Video reproduction and timing](simulation/demo/integration-preview/README.md) Â· [Current status and roadmap](STATUS.md)

## Run the interactive simulator

For the integrated Capstone dashboard, Mosquitto, and ONNX-enabled C++ daemon,
use [the Docker Compose setup](integration/README.md). This branch bundles the
complete codebase (`daemon/`, `dashboard/`, `ml/edge-inference/`, `ml/reference/`,
`simulation/`, `design-baseline/`, and `integration/`) without Git submodules.

Use Python 3.12 or 3.13 and a WebGL-capable browser. Node.js 22 or newer is used for dashboard regression tests. The default Python workbench runs locally against virtual hardware and an in-process broker.

```powershell
git clone https://github.com/DyausG/SolarSweeper-Simulation.git
cd SolarSweeper-Simulation
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe simulation/run_simulation.py --serve --host 127.0.0.1 --port 8080
```

On macOS or Linux, create the environment with `python3.12 -m venv .venv` and run the same Python commands with `.venv/bin/python`. See the [verification record](docs/VERIFICATION.md) for the platforms actually exercised.

Open [localhost:8080](http://127.0.0.1:8080/). Use **Start run** for the default SCN-A03, or select and load another scenario. Use **Camera** for live or captured inspection frames and **Inspector** for panel setup, virtual faults, data, events and fleet. Serve on loopback. The development HTTP server has no authentication.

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

The workbench shows the stop request, acknowledgment, serial-confirmed output inhibition and modeled settling separately. The virtual controller represents EC01 firmware behavior. Cleaning performance, camera geometry and stopping behavior are simulation outputs.

## Scenarios and tests

Use the virtual environmentâ€™s interpreter for the `python` commands below. Run from the repository root.

```text
python simulation/run_simulation.py --list-scenarios
python simulation/run_simulation.py --scenario SCN-A03
python simulation/tests/run_p0_a_verification.py --artifacts-dir simulation/reports/remediation/local-p0a-01
node --test simulation/tests/test_dashboard_stop_freshness.cjs
node --test simulation/reports/remediation/P0-A/2026-11-21-identity-correction/review_probe.cjs
```

Run `python simulation/run_simulation.py --run-all-scenarios` for fresh JSON and Markdown results in `.artifacts/scenarios`. Use a scratch checkout for `--export-cad`, which regenerates tracked CAD exports. See the technical audit for the browser suite and native prerequisites.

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

The experimental C++ bridge runs against virtual hardware on POSIX with an external daemon build and compatible models. It supports an optional offscreen MuJoCo camera. Its full end-to-end acceptance, the production React dashboard and the final frame-guided physical profile remain open.

The owner can grant teammate or mentor access in **Settings â†’ Collaborators â†’ Add people**. Invite their GitHub account and have them accept. Personal private repositories grant collaborators write access, so confirm that role is suitable before inviting someone who only needs to watch the video. [GitHub collaborator instructions](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/repository-access-and-collaboration/inviting-collaborators-to-a-personal-repository)
