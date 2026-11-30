# External dependencies and ownership

The current EC01 simulator uses the local Python/JavaScript stack. The following revisions were inspected for future integration. Their working copies and model weights stay outside this repository.

| Component | Inspected revision | Interface and planned relationship |
|---|---|---|
| [Edge inference and optimization](https://github.com/MiffyTheHuman/solar-panel-edge-inference/tree/6b7777d54606762770145577eac303ceca059214) | `6b7777d54606762770145577eac303ceca059214` | OpenCV/C++ and ONNX Runtime, INT8 MobileNet gate at 224 pixels and YOLO detector at 640 pixels. Pin model and preprocessing with a reusable frame adapter |
| [ML pipeline](https://github.com/vanshbhasin100/autonomous-solar-panel-cleaning-module/tree/f95d2c3ab15147f5768264a77bae119330bcb5d2) | `f95d2c3ab15147f5768264a77bae119330bcb5d2` | Python BGR input, RGB preprocessing, gate and detection outputs. Use as an offline parity reference. Training data/splits and a reproducible training pipeline were unavailable in the inspected tree |
| [Dashboard source](https://github.com/rohanmalhotracodes/Capstone/tree/8236dff2c2180577dc71301c849064ae10ba1053) | `8236dff2c2180577dc71301c849064ae10ba1053` | React frontend, currently mock start/stop and timer-based telemetry. Future local REST/WebSocket and camera adapters |
| [Edge daemon](https://github.com/RitwikGupta-0501/Solar-Sweeper-Edge-Daemon/tree/a46294417f5b1c05758e7ddd5b919dcad9649eee) | `a46294417f5b1c05758e7ddd5b919dcad9649eee` | C++ FSM, HAL, MQTT command topic, serial and ONNX/V4L2 seams. Default vision artifact absent, detector class maps and serial contracts require reconciliation. Native daemon build is unverified |
| [Deployed dashboard](https://huggingface.co/spaces/rohanmalhotracodes/solar-sweeper/tree/ce082569b1cb817482955ca0f3c1895fa9634c9a) | `ce082569b1cb817482955ca0f3c1895fa9634c9a` | Static preview artifact. Served JS matched the Space blob. Its exact upstream React source revision remains unproven |

The [source inventory](../simulation/demo/integration-preview/source_inventory.json) records filenames, full hashes and sizes for the ONNX/PT/PTH/TorchScript artifacts. The two INT8 ONNX files are `best_nano_int8.onnx` and `mobilenet_binary_int8.onnx`. The [CPU smoke probe](../simulation/demo/integration-preview/model_probe.json) used ONNX Runtime 1.32.0 and two synthetic images. It provides a model-load and tensor check. The daemon targets ONNX Runtime 1.18.0 and still needs compatibility and calibration work.

## Acquire an exact revision if needed

Use independent opt-in Git checkouts with detached pinned revisions. For example, from the repository root in PowerShell or Bash:

```text
git init .external/edge-inference
git -C .external/edge-inference fetch --depth 1 https://github.com/MiffyTheHuman/solar-panel-edge-inference.git 6b7777d54606762770145577eac303ceca059214
git -C .external/edge-inference checkout --detach FETCH_HEAD
git -C .external/edge-inference rev-parse HEAD
```

Substitute the repository URL and exact revision from the table for the other components. The Space fetch URL is `https://huggingface.co/spaces/rohanmalhotracodes/solar-sweeper`. Confirm the reported revision matches the pin. Upstream access and commit retention remain prerequisites. Fetch only when the exercise needs that component. No bootstrap downloads from these sources.

Ownership stays with the respective maintainers. No repository-level license grant was identified in the inspected external revisions. Runtime libraries, model code, trained weights, training data and deployed bundles may each have separate terms. Obtain the relevant permissions and attribution from the maintainers before redistribution or embedding. This repository assigns no new license. Existing source attributions are retained.
