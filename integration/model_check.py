"""Generate the EC01 gate profile and optionally compare ONNX with the ML handoff."""
import argparse
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import onnxruntime as ort
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simulation.sim.scenarios import SCENARIO_CATALOGUE, build_simulation_stack

MODELS = (
    "mobilenet_binary_int8.onnx",
    "best_nano_int8.onnx",
)


def run_model(session, rgb, *, gate):
    size = 224 if gate else 640
    if gate:
        resized = np.array(Image.fromarray(rgb).resize((size, size), Image.Resampling.BILINEAR))
    else:
        # Match the simulator daemon's stretched detector input.
        h, w = rgb.shape[:2]
        y = (np.arange(size, dtype=np.float32) / np.float32(size / h)).astype(np.intp)
        x = (np.arange(size, dtype=np.float32) / np.float32(size / w)).astype(np.intp)
        resized = rgb[y[:, None], x[None, :]]
    data = resized.astype(np.float32) / np.float32(255)
    if gate:
        data = (data - np.array([.485, .456, .406], dtype=np.float32)) / np.array([.229, .224, .225], dtype=np.float32)
    tensor = np.ascontiguousarray(data.transpose(2, 0, 1)[None])
    output = session.run(None, {session.get_inputs()[0].name: tensor})[0]
    if not np.isfinite(output).all():
        raise ValueError("Non-finite ONNX output")
    if gate:
        assert output.shape == (1, 2), output.shape
        scores = np.exp(output[0] - output[0].max())
        return float(scores[1] / scores.sum())
    assert output.shape == (1, 6, 8400), output.shape
    return output[0]


def calibrate(gate, detector):
    cases = {}
    for sid in ("SCN-A01", "SCN-A03", "SCN-B01", "SCN-B03"):
        _, env, plant, _, _, daemon = build_simulation_stack(SCENARIO_CATALOGUE[sid])
        frames = []
        for position in (0.0, 250.0, 580.0, 980.0):
            plant.x_mm = position
            rgb = daemon.camera.capture(env, plant)
            output = run_model(detector, rgb, gate=False)
            frames.append({
                "position_mm": position,
                "gate": run_model(gate, rgb, gate=True),
                "class_peaks": output[4:, :].max(axis=1).tolist(),
            })
        cases[sid] = frames
    clean_max = max(frame["gate"] for frame in cases["SCN-A01"])
    dirty_min = min(frame["gate"] for frame in cases["SCN-A03"])
    separated = clean_max < dirty_min
    return {
        "threshold": (clean_max + dirty_min) / 2 if separated else 0.20,
        "diagnostic_only": not separated,
        "clean_maximum": clean_max,
        "dirty_minimum": dirty_min,
        "cases": cases,
    }


def reference_clips(reference, gate, detector):
    import cv2
    import torch

    sys.path.insert(0, str(reference))
    from pipeline_execution import SolarSweeperPipeline

    torch.set_num_threads(2)
    pipeline = SolarSweeperPipeline(
        str(reference / "mobilenet_binary_traced.pt"),
        str(reference / "best_nano.pt"),
    )
    results = {}
    for name in ("Debris.mp4", "dust.mp4"):
        capture = cv2.VideoCapture(str(reference / name))
        try:
            frame_count = int(capture.get(cv2.CAP_PROP_FRAME_COUNT))
            if frame_count <= 0:
                raise RuntimeError(f"No decodable frames in {name}")
            rows = []
            for position in np.linspace(0, frame_count - 1, num=min(8, frame_count), dtype=int):
                capture.set(cv2.CAP_PROP_POS_FRAMES, int(position))
                ok, bgr = capture.read()
                if not ok:
                    raise RuntimeError(f"Could not read {name} frame {position}")
                ref = pipeline.predict_frame(bgr)
                rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
                alternatives = run_model(detector, rgb, gate=False)
                rows.append({
                    "frame": int(position),
                    "reference_gate": ref["prob_contam"],
                    "onnx_gate": run_model(gate, rgb, gate=True),
                    "reference_detections": len(ref["detections"]),
                    "onnx_candidates_before_nms": int((alternatives[4:, :].max(axis=0) >= 0.2).sum()),
                })
            results[name] = rows
        finally:
            capture.release()
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--models", type=Path, required=True)
    parser.add_argument("--profile", type=Path, required=True)
    parser.add_argument("--reference", type=Path)
    args = parser.parse_args()
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    paths = [args.models / name for name in MODELS]
    gate, detector = [
        ort.InferenceSession(str(path), sess_options=opts, providers=["CPUExecutionProvider"]) for path in paths
    ]
    profile = calibrate(gate, detector)
    profile["onnxruntime"] = ort.__version__
    profile["weights"] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    if args.reference:
        profile["recorded_clips"] = reference_clips(args.reference, gate, detector)
    report = json.dumps(profile, indent=2)
    args.profile.write_text(report + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
