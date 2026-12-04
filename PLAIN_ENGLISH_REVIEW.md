# SolarSweeper review in plain English

The review branch gives the 3D scene the full width, puts run controls in one toolbar and keeps the run sequence, measurements and stop evidence together below the scene. It runs the existing EC01 virtual gantry. The approved physical machine rides on the reinforced panel frame and needs its own simulation profile.

## What was happening

I reproduced two cases where the robot kept cleaning beyond the headless time limit. A camera rule written for photo inputs also ran on the simulator’s drawn images. It mistook reflections and pale dust for deposits and sometimes sent water to the wrong zones. The logic now uses that rule only with photos. In the procedural cases, the heavy-soil example uses Zone B and the glare example runs dry.

I also reproduced the old screen showing Idle while a low-battery startup had already faulted. The page could miss a poll and leave the last label in place. Some conflicting requests also returned success even when the controller started nothing. Start now depends on the simulator’s actual readiness and reports a rejected start. Clean panels and an occluded lens can still finish without a cleaning pass. The 50-node test now runs a real virtual workload, with the main gantry intentionally idle as the independent nodes report telemetry.

When I resumed, the earlier perception, command and camera fixes were in place. The browser run had stopped after the watchdog scenario. The virtual controller was rebooting over and over because the injected software hang survived the reset. Each reboot invalidated the evidence that the gantry had settled, so the Load and Reset controls could briefly become available and then fail. The controller now reboots once, keeps its fault latched and allows a fresh scenario after the virtual gantry settles.

## Why this layout

I rendered three concepts. Scene & Instruments keeps the full 3D view during everyday operation. Run Journal reserves space for a permanent scenario and run library. Correlation Bench places the 3D world and camera side by side. I chose Scene & Instruments to preserve the view while making the camera, fault tools and records easy to open. [Design studies and references](docs/review/DESIGN_REVIEW.md)

[Original main interface](docs/review/screenshots/before-main.jpg) · [Interrupted review interface](docs/review/screenshots/interrupted-workbench.jpg) · [New interface during maintenance](docs/review/screenshots/after-active.jpg) · [All captured states](docs/review/screenshots/README.md)

## What you can use

- Start, pause, resume, controlled stop, emergency stop, reset and scenario selection act on the virtual simulator. After a run, Reset and Load wait for inhibited outputs and modeled settling. The workbench shows whether a stop was requested, whether the controller acknowledged it, whether outputs were confirmed off and whether the simulated plant settled.
- Drag to orbit, scroll to zoom, use the four camera presets, frame the scene with **F**, or toggle the grid and simulated soiling overlay. In **Camera**, Inspection pairs the last captured image with its detections. Follow head moves the view with the robot.
- Open **Inspector** for panel inputs, virtual faults, motion and controller readings, events, telemetry and jobs. Outside the 50-node case, companion example rows are marked illustrative.
- Faults still lead to their expected stop or recovery behavior. The leaking-line case now starts a dose before the leak shuts it down. The MQTT case keeps running through an outage and replays buffered readings when the link returns.

## Try it before approving

Use PowerShell with Python 3.12 or 3.13 available as `python`, and GitHub access to the repository.

```powershell
git clone --branch review/simulation-stabilization-ui-overhaul https://github.com/DyausG/SolarSweeper-Simulation.git SolarSweeper-review
cd SolarSweeper-review
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe simulation/run_simulation.py --serve --host 127.0.0.1 --port 8080
```

Open [the local workbench](http://127.0.0.1:8080). Run A03 to see a localized dose, pause, inspect the camera, then resume. Load C03 after completion, run it, and check the roller-jam fault and stopped outputs before resetting. Try F01 for a network interruption and F03 for the 50-node fleet workload. The [technical audit](TECHNICAL_AUDIT_AND_REMEDIATION.md) lists all scenarios and the automated and browser test commands.

All 21 scenarios passed headless and reached their expected end states in Edge. That includes eight intended faults and one emergency stop. The Python run passed 49 tests and skipped seven Linux/native integration cases. The review changes apply to virtual hardware. Native C++ and ONNX integration still needs an end-to-end Linux run and independent stop verification. Final physical-design simulation and physical validation are separate work.
