# SolarSweeper mentor demonstration

[Play the video](SolarSweeper_Simulation_Demo.mp4) · [Representative frames](contact_sheet.jpg) · [Decode and blank-frame check](video_verification.json)

88 seconds, 1920×1080, 24 fps, H.264, silent. **HW-V1-A/EC01 reference gantry.** The Option A crawler is a separate mechanical profile.

| Video time | What the viewer sees |
|---|---|
| 00:00–00:18 | Gantry overview, provisional overhead camera body and sightlines, and the initial contaminated synthetic camera frame |
| 00:18–00:34 | Start, homing, initial heuristic detection, and positioning for a Zone B dose |
| 00:34–00:44 | Stationary dose in Zone B with camera and water readouts |
| 00:44–01:18 | Brush rotates during traverse, soil visibly recedes, then the robot returns and inspects again |
| 01:18–01:28 | At-home completion, brush at zero speed and outputs confirmed off by the virtual serial path |

## Provenance

- **Genuine simulator execution.** The script starts the local SCN-A03 orchestrator in memory and advances it at 50 Hz. It captures simulator observations at 5 Hz. It also captures the exact RGB frames consumed by built-in inspections and the corresponding heuristic results. Gantry motion, brush speed/angle, dose, water usage, soil fields, FSM and stop confirmation come from the simulator. The final trace records 2.29 mL in Zone B and 98.45% modeled cleanliness. These are synthetic quantities. The stubborn deposit is only partly removed.
- **Presentation choices.** Cinema views, cut timing, 3D brush markings, sightlines, the provisional camera body and droplets are rendered for the demonstration. The drops are keyed to modeled Zone B flow. The panel uses a texture from the simulated soil and water arrays. The dashboard-style HUD is composed from sampled state. The start caption represents `DigitalTwinOrchestrator.start()`, the function used by the simulator's Start endpoint. This video is a time-edited depiction of a run.
- **Deferred behavior.** The camera imagery is the current orthographic synthetic feed, separate from the perspective 3D presentation. It does not use the illustrative stand's transform. The supplied trained models, C++ daemon and deployed React UI do not drive the replay. The optional model probe is an independent diagnostic.

## Reproduce locally

From the repository root, use Python 3.12 in an isolated environment. The video encoder is bundled with `imageio-ffmpeg`.

```powershell
python -m pip install -r requirements-demo.txt
python simulation/demo/integration-preview/render_preview.py --output .artifacts/reproduced-demo.mp4
python tools/verify_video.py .artifacts/reproduced-demo.mp4
```

`render_preview.py --still 39 --output example.png` previews a single edit time. The historical verifier `verify_video.py` in this demo folder generates the contact sheet, extracts eight frames and overwrites the recorded decoder log and thumbnails. Use it in a scratch checkout if you need regenerated images. A different encoder build or system font can change the regenerated file hash. [Render log](render.log) · [Decoder log](decode.log)

Optional model check. Install `onnxruntime==1.32.0` into that same environment and pass the edge inference repository's `edge_inference/models` directory at commit `6b7777d54606762770145577eac303ceca059214` to `probe_models.py`. The probe loads actual ONNX weights and writes outputs to stdout. It invokes only a CPU model on two synthetic frames. [Model probe results](model_probe.json)

The 15 focused dashboard tests passed, and the current 100-file locked EC01 manifest and 510 previously tracked files matched the recorded hashes. [Dashboard tests](dashboard-tests.log) · [Preservation evidence](preservation.json)
