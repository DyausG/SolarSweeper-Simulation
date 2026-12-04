# Autonomous Solar Panel Cleaning Module

Source code, edge inference pipeline, dataset preparation, model calibration, and evaluation for autonomous gantry-mounted solar panel cleaning.

## System Architecture

The robot uses a **Two-Stage Cascaded Edge Pipeline** to minimize compute and power draw on embedded hardware (Raspberry Pi + Pi Camera):

1. **Stage 1 (MobileNetV3-Small @ 224x224)**: High-speed binary gatekeeper (`Clean` vs. `Contaminated`). Runs continuously at 100+ FPS on CPU.
2. **Stage 2 (YOLOv8-Nano @ 640x640)**: Precision localizer for debris and dirt. Triggered **only** when Stage 1 detects contamination.

```
       [ Pi Camera on Gantry ]
                  │
                  ▼
       [ Stage 1: MobileNetV3 ] ──(Clean: p < 0.20)──▶ [ Gantry Forward / Skip YOLO ]
                  │
            (Contaminated: p >= 0.20)
                  │
                  ▼
       [ Stage 2: YOLOv8-Nano ] ─────────────────────▶ [ Localize Bounding Boxes ]
                                                      [ Trigger Cleaner / Brushes ]
```

---

## Setup

Use Python 3.10 or newer, then install dependencies:

```powershell
python -m pip install -r requirements.txt
```

---

## Running the Cascaded Gantry Pipeline

Run the unified two-stage pipeline on live camera, video, or photos:

### 1. Interactive File Picker (GUI)
```powershell
python pipeline_execution.py
```

### 2. Live Camera / Pi Camera Feed
```powershell
python pipeline_execution.py --camera
```

### 3. Headless Edge Deployment (Raspberry Pi)
```powershell
python pipeline_execution.py --source /path/to/video_or_folder --headless
```

### 4. Custom Thresholds & Overrides
```powershell
python pipeline_execution.py --mobilenet-thresh 0.20 --yolo-conf 0.25 --yolo best.pt
```

Annotated output with real-time Heads-Up Telemetry (status badge, latency breakdown, bounding boxes, gantry actuator status) is saved under `demo_output/`.

---

## Benchmarks & Performance Calibration

- **Threshold Calibration** (`scripts/calibrate_mobilenet_threshold.py`):
  Calibrates decision thresholds across the test split. At threshold `0.20`, Stage 1 achieves **95.2% recall** (at `0.15`, **96.8% recall**), ensuring soiled panels are never skipped while bypassing YOLO on ~75% of clean panels.

- **Latency Benchmark** (`scripts/benchmark_models.py`):
  - Stage 1 (MobileNetV3 TorchScript): **~4.5 ms / 220+ FPS**
  - Stage 2 (YOLOv8n): **~8.3 ms / 120 FPS**
  - Two-Stage Gating: Drastically reduces thermal throttling and power draw on Raspberry Pi.

- **Dataset Deduplication** (`scripts/deduplicate_boxes.py`):
  Strips exact duplicate bounding box annotations from training splits.

---

## Raspberry Pi & Gantry Hardware Notes

- **Camera Optics**: Mount a Circular Polarizing Filter (CPL) on the Pi Camera lens to suppress outdoor glass glare and reflections.
- **Vibration & Focus**: Lock autofocus manually (`AfModeManual`) at fixed panel distance to prevent lens hunting.
- **Exposure**: Use high shutter speed (e.g. 1/500s) to eliminate motion blur while the gantry sweeps.
- **Edge Acceleration**: Models can be exported to NCNN, ONNX, or TFLite INT8 for embedded execution.
