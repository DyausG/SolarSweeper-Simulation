# SolarSweeper Digital Twin & Software-in-the-Loop (SIL) Simulation

A hybrid 3D CAD, physics, byte-accurate embedded firmware SIL, overhead synthetic vision, cloud MQTT/SQLite/REST backend, and interactive WebGL1 Digital Twin environment built directly against the authoritative **`design-baseline/hardware-v1` (HW-V1-A / EC01)** architecture.

> [!IMPORTANT]
> **Baseline Integrity Guarantee:** This simulation reads `design-baseline/hardware-v1/` strictly read-only (`parameters.json`, `calculations/results.json`, `tools/protocol.py`, `tools/calculate.py`, `tools/geometry.py`, `bench/telemetry-schema.json`, `bench/commissioning-profile.json`). No authoritative baseline files are modified.

---

## 1. Architecture Overview

```text
  SolarPanelEnvironment (240x126 @ 5 mm: dust, stubborn soil, 3-zone water, PR)
         │
         ▼ (rendered RGB camera + glare/shadow/occlusion noise)
  SyntheticOverheadCamera (IMX708 640x368) ──▶ SolarVisionPipeline (Edge AI)
         │                                                │
         │                                                ▼ Zone Mask + Nav
  GantryPhysics3D (stepper, belt slip, ──▶ HardwarePlant ◀── EdgeDaemon (TinyFSM +
   shaft torsion, yaw skew, 60mm pivot)   (INA226, AS5600,     SQLite offline cache)
                                           TPS3431 230ms WD,        │
                                           200mL float, leak)       │ COBS + CRC16
                                                  ▲                 │ 28B Header / <=160B
                                                  └───────▶ PicoFirmwareSIL ◀───────┘
                                                                    │
                                                                    ▼ (MQTT -> SQLite)
                                                  InProcessMQTTBroker & TelemetryRepository
                                                                    │
                                                                    ▼ (REST + Zero-CDN WebGL1)
                                                  Browser 3D CAD Twin & Fleet Dashboard
```

### Module Map

| Directory / File | Responsibility |
|---|---|
| `simulation/cad_assets/export_cad.py` | Parametric watertight CAD generator exporting 7 STL + Wavefront OBJ meshes, `cad_scene_manifest.json`, `solarsweeper.urdf`, `solarsweeper_mjcf.xml`, and Webots `solarsweeper.wbt` + supervisor controller |
| `simulation/sim/config.py` | Authoritative read-only loader for HW-V1-A / EC01 parameters and `ss.hw.v1.ec01` schema validator |
| `simulation/sim/environment.py` | 2D spatial panel model (`240 x 126` grid at `5 mm/cell`), 3-zone 18-emitter fluid dispersion, empirical roller soil removal, IEC 61724-1 PR calculation |
| `simulation/sim/physics_3d.py` | Rigid-body & belt-compliant gantry physics (`1200 mm` stroke, left/right belt slip, drive-shaft torsional skew, `60 mm` pivot head contact coupling, stall/hard-limit logic) |
| `simulation/sim/sensors_actuators.py` | AGM battery Sag (`VBATT_ADC`, `V_BATT_PROTECTED`), 5V/12V rails, K1 relay decay, TPS3431 external 230 ms watchdog, AS5600 encoders, INA226 current sense, Hall tach, limit switches, 200 mL reserve float, `LEAK_ADC` |
| `simulation/sim/pico_sil.py` | Byte-accurate RP2040 firmware SIL importing `design-baseline/hardware-v1/tools/protocol.py` directly (12 opcodes, `SEQ_CONFLICT`/duplicate replay, 250 ms command lease, paginated `<128 B` `OP_STATUS` snapshots) |
| `simulation/edge/camera_synth.py` | Synthetic IMX708 640x368 top-down camera renderer (panel cell texture, glare, angled cloud/pole shadows, lens occlusion, carriage rendering) |
| `simulation/edge/vision.py` | 2-stage computer vision pipeline: solar panel / boundary localization, calibrated warmth shift dust detection, glare rejection, Zone A/B/C mask generation |
| `simulation/edge/daemon.py` | Raspberry Pi 4B/5 Edge AI host FSM (`IDLE -> HOMING -> CLEANING -> DRY_POLISH -> RETURN_HOME -> COMPLETED/ERROR/EMERGENCY_STOP`), virtual serial noise channel, telemetry assembler, offline queue |
| `simulation/sim/scenarios.py` | Deterministic 21-scenario test & verification matrix across Groups A–F |
| `simulation/cloud/broker_backend.py` | Thread-safe `InProcessMQTTBroker`, SQLite `TelemetryRepository`, `DigitalTwinOrchestrator`, REST API, and static file server |
| `simulation/cloud/dashboard/` | Zero-dependency WebGL1 3D CAD viewer (loads real `.obj` meshes from `cad_scene_manifest.json`), live soiling heatmap, telemetry monitor, fault injector, E-Stop, and Fleet table |
| `simulation/run_simulation.py` | Unified CLI entry point |
| `simulation/tests/test_full_pipeline.py` | Comprehensive `unittest` verification suite |

> [!NOTE]
> Empirical cleaning efficiencies, dust adhesion weights, and sensor/vision noise coefficients are explicitly parameterized simulation assumptions and require physical bench validation before claiming real-world cleaning performance.

---

## 2. Quickstart CLI Commands

Run commands from the repository root:

```bash
# 1. Regenerate watertight CAD meshes, URDF, MuJoCo MJCF, and Webots world
python simulation/run_simulation.py --export-cad

# 2. List all 21 engineering & fault scenarios
python simulation/run_simulation.py --list-scenarios

# 3. Run a single scenario headless and print JSON telemetry/metrics
python simulation/run_simulation.py --scenario SCN-A03

# 4. In a scratch checkout, run all 21 scenarios and regenerate JSON/Markdown reports
python simulation/run_simulation.py --run-all-scenarios

# 5. Launch the live WebGL1 3D Digital Twin & Fleet Management dashboard
python simulation/run_simulation.py --serve --host 127.0.0.1 --port 8080
```

Then open `http://127.0.0.1:8080/` in any modern WebGL-capable browser.

### Running Automated Tests

```bash
python -m unittest discover -s simulation/tests -v
```

*(Note for local Windows environments where `python` points to the Windows Store alias: invoke the active interpreter explicitly, e.g. Python 3.12+ with `numpy` and `scipy` installed.)*

---

## 3. Exported 3D CAD & Robotics Formats

`simulation/cad_assets/export_cad.py` constructs closed, watertight manifold triangle meshes directly from `design-baseline/hardware-v1/cad/assembly-envelopes.json` and writes:

- **Binary STL & Wavefront OBJ (`simulation/cad_assets/meshes/`):**
  - `fixed_frame`
  - `solar_panel`
  - `moving_bridge`
  - `cleaning_head`
  - `roller_brush` (`630 mm` width)
  - `sync_shaft`
  - `applicator_bar` (`+35 mm` offset ahead of roller center)
- **Scene Manifest:** `simulation/cad_assets/cad_scene_manifest.json`
- **ROS / Gazebo / PyBullet / Isaac Sim URDF:** `simulation/cad_assets/solarsweeper.urdf`
- **MuJoCo MJCF:** `simulation/cad_assets/solarsweeper_mjcf.xml`
- **Webots World & Supervisor Controller:** `simulation/cad_assets/webots/worlds/solarsweeper.wbt` and `simulation/cad_assets/webots/controllers/solarsweeper_supervisor/solarsweeper_supervisor.py`

---

## 4. Scenario Catalogue (21 Scenarios across Groups A–F)

| Group | IDs | Coverage |
|---|---|---|
| **A — Commissioning & Nominal Operations** | `SCN-A01..A04` | Raised-head commissioning zero-actuator schema lock, clean dry verify, heavy uniform dust 3-zone wet clean, mixed stubborn patches |
| **B — Environmental & Perception Challenges** | `SCN-B01..B03` | Specular solar glare rejection, diagonal mounting pole shadow, camera lens occlusion safe abort |
| **C — Mechanical & Actuator Faults** | `SCN-C01..C04` | Obstacle stall detection, asymmetrical twin-belt slip & yaw skew stop, roller jam INA226 trip, left home limit wire-break |
| **D — Fluid & Cleaning Process Faults** | `SCN-D01..D03` | Low-water 200 mL reserve stop, fluid leak ADC trip (`LEAK_ADC > 1000`), clogged Zone B pump detection |
| **E — Electrical, Watchdog & Serial Faults** | `SCN-E01..E04` | High internal resistance battery sag, Pico hang & TPS3431 230 ms watchdog latch (`boot_id` increment), >250 ms daemon freeze lease timeout, 15% UART CRC/COBS corruption retry recovery |
| **F — Cloud, Fleet & Safety Interface** | `SCN-F01..F03` | Network outage offline SQLite cache & reconnect replay, dashboard remote E-Stop (`<100 ms`), 5-unit concurrent fleet telemetry stress test |
