# Solar Panel Edge Inference

Edge inference layer for an automated solar panel cleaning system.

This project bridges the trained computer vision models with a lightweight C++ inference pipeline designed for deployment on a Raspberry Pi.

## System Overview

The edge pipeline uses a two-stage cascade:

```text
Camera Frame
     │
     ▼
MobileNetV3-Small
224 × 224
     │
     ├── Clean ───────────────► No Debris
     │
     └── Contaminated
              │
              ▼
         YOLOv8-Nano
         640 × 640
              │
              ▼
       Debris Detection
```

The first stage acts as a lightweight gatekeeper. YOLO inference is only triggered when contamination is detected.

## Models

### Stage 1 — MobileNetV3-Small

- Input: `224 × 224`
- Task: Clean vs Contaminated classification
- Format: ONNX
- Quantization: INT8
- Contamination threshold: `0.20`

The model outputs two class probabilities:

```text
Class 0 → Clean
Class 1 → Contaminated
```

If the contamination probability is greater than or equal to `0.20`, the frame is passed to Stage 2.

### Stage 2 — YOLOv8-Nano

- Input: `640 × 640`
- Task: Debris/dirt detection
- Format: ONNX
- Quantization: INT8
- Confidence threshold: `0.20`
- NMS threshold: `0.45`

## Model Conversion Pipeline

```text
PyTorch / TorchScript
        │
        ▼
      ONNX
        │
        ▼
     INT8
        │
        ▼
ONNX Runtime C++
        │
        ▼
   Edge Inference
```

Conversion and quantization scripts are provided in:

```text
edge_inference/scripts/
```

## Model Size Reduction

| Model | Original | INT8 |
|---|---:|---:|
| MobileNetV3-Small | ~5.80 MB | ~1.58 MB |
| YOLOv8-Nano | ~11.70 MB | ~3.20 MB |

INT8 quantization significantly reduces model storage requirements while retaining usable inference performance.

## C++ Edge Pipeline

The C++ implementation uses:

- C++17
- ONNX Runtime
- OpenCV

The main inference daemon is:

```text
edge_inference/cpp/edge_inference.cpp
```

The pipeline performs:

1. Open camera/video source
2. Capture frame
3. Preprocess frame
4. Run MobileNet inference
5. Determine contamination
6. Skip YOLO if the frame is clean
7. Run YOLO if contamination is detected
8. Postprocess detections using confidence filtering and NMS
9. Return the final debris result

## Testing

The `tests/` directory contains Python tests for:

- Original MobileNet inference
- FP32 ONNX MobileNet inference
- INT8 MobileNet inference
- ONNX YOLO inference
- INT8 YOLO inference

The C++ directory also contains standalone inference tests for both models.

## Project Structure

```text
solar-panel-edge-inference/
└── edge_inference/
    ├── cpp/
    │   ├── edge_inference.cpp
    │   ├── test_onnx.cpp
    │   └── test_yolo.cpp
    │
    ├── models/
    │   ├── mobilenet_binary_int8.onnx
    │   └── best_nano_int8.onnx
    │
    ├── scripts/
    │   ├── export_mobilenet.py
    │   ├── export_yolo.py
    │   ├── quantize_mobilenet.py
    │   └── quantize_yolo.py
    │
    └── tests/
        ├── test_mobilenet_fp32_onnx.py
        ├── test_mobilenet_int8.py
        ├── test_mobilenet_onnx.py
        ├── test_mobilenet_original.py
        ├── test_yolo_int8.py
        └── test_yolo_onnx.py
```

## Requirements

- Python 3.13+
- PyTorch
- Ultralytics
- ONNX
- ONNX Runtime
- OpenCV
- C++17 compiler
- ONNX Runtime C++ API
- OpenCV C++ libraries

## Purpose

This repository contains the edge-side model conversion, quantization, testing, and C++ inference components developed for the automated solar panel cleaning system.

The target deployment platform is a Raspberry Pi, with an emphasis on reducing model size and keeping inference lightweight enough for edge deployment.
