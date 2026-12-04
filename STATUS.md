# SolarSweeper status

| Area | Current state |
| --- | --- |
| HW-V1-A/EC01 | Python software-in-the-loop gantry and browser workbench. The same timeline drives the interactive and headless cases. |
| Workbench | Full-width EC01 viewport, run toolbar, live transition and travel instruments, paired inspection images, independent stop evidence and an inspector for setup, virtual faults, events and fleet. |
| Native bridge | C++ daemon, SIM2 RGB, Pico PTY, MQTT/SQLite and optional offscreen MuJoCo camera integration are in source. Full POSIX/ONNX and native stop acceptance remain open. |
| Safety semantics | Virtual output inhibition and simulated settling have separate evidence. Historical P0-A evidence remains available for independent sign-off. |
| Final hardware | The approved frame-guided platform and measured physical correlation remain a separate profile. |
| Mentor demo | Recorded EC01 A03 simulation. [Video and reproduction](simulation/demo/integration-preview/README.md). |

See the [review audit](TECHNICAL_AUDIT_AND_REMEDIATION.md) for case-by-case and control evidence. The [integrated simulation plan](simulation/plans/integrated-simulation/SIMULATION_INTEGRATION_TECHNICAL_PLAN.md) captures the earlier integration direction and its acceptance gates.
