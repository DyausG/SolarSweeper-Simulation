# Workspace design review

Open [the concept prototype](concepts/index.html) locally. It switches between three rendered studies using genuine EC01 scene and camera captures. The concept controls and example traces illustrate the layout. The actual simulator binds its controls and plots to runtime data.

| Study | Primary workflow | Trade-off |
| --- | --- | --- |
| [Scene & Instruments](concepts/scene-and-instruments.jpg) | Run and supervise. A full-width scene sits above one instrument band. The inspector opens when an operator needs configuration, fault detail or a record. | Strongest view of the physical process and transport controls. A separate camera view handles perception inspection without squeezing the everyday 3D view. |
| [Run Journal](concepts/run-journal.jpg) | Prepare tests and compare outcomes. The scenario and recorded-run library stays visible on the left, alongside the selected run’s chronology. | Strongest for history and repeatability. The permanent library competes for width and suggests replay and run selection beyond the current backend. |
| [Correlation Bench](concepts/correlation-bench.jpg) | Compare the 3D world with camera and inspection data. The scene is split and follow-up channels align on a time band. | Strongest parallel inspection. Both views are smaller, and a full synchronized replay facility would require a larger data-authoring change. |

**Selected: Scene & Instruments.** It supports run preparation, supervision and shutdown at desktop and laptop widths while keeping the 3D scene dominant. Reuse the journal’s chronological evidence in the inspector and keep the camera’s captured frame and metrics together. The browser and renderer remain framework-free. The existing WebGL engine and server command contract can supply this layout without a migration.

## Reference review

- Fusion’s desktop overview places model navigation in the context of the viewport and separates it from workspace commands. SolarSweeper keeps camera, visibility and fit actions against the scene. [Autodesk Fusion desktop overview and annotated screenshot](https://help.autodesk.com/view/fusion360/ENU/?contextId=LP-STEPS-P13N-SNP-GS-OTH-CRD-1)
- Isaac Sim uses distinct viewport, run toolbar and property roles. The primary run bar stays visible with the optional inspector closed. [Isaac Sim interface reference and screenshots](https://docs.isaacsim.omniverse.nvidia.com/6.2.0/gui/reference_user_interface.html)
- Foxglove couples image, plot and 3D views around timestamps. The inspection feed here keeps the exact captured frame and overlay together. The travel trace draws accepted samples from the live run clock. [Foxglove workspace example](https://docs.foxglove.dev/docs/getting-started-guide) · [Playback and timestamps](https://docs.foxglove.dev/docs/visualization/playback)
- WinCC’s machine overview exposes operational state close to the primary controls. The workbench gives emergency stop a fixed location and separates request, acknowledgment, output inhibition and modeled rest. [Siemens WinCC machine overview, figure 3-1](https://cache.industry.siemens.com/dl/files/276/109996276/att_1352686/v1/109996276_OpenCircuitVoltageTestMachine_DOC_V1_0_en.pdf#page=20)
- Linear’s published comparison uses quiet chrome, compact navigation and consistent alignment. The design uses graphite surfaces, subdued secondary elements and a small set of icons attached to familiar viewport actions. [Linear interface refresh and comparisons](https://linear.app/now/behind-the-latest-design-refresh)

## Live evaluation

The initial Edge capture exposed clipping along the lower gantry rail. I increased the framing distance and adjusted the center before the final run. The final 1440 and 1024 captures keep the whole assembly visible, and at 430 pixels the toolbar wraps and the instrument deck becomes two columns. Camera inspection holds the exact captured image and overlay while the main toolbar stays available. The inspector opens over part of the viewport and closes with Escape to return focus to its opener. [Ready, running, paused, camera, fault and compact captures](screenshots/README.md)
