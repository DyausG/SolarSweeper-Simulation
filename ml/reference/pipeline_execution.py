"""Solar Sweeper AI - Two-Stage Cascaded Gantry Pipeline.

Stage 1: MobileNetV3-Small binary gatekeeper (Clean vs. Contaminated).
Stage 2: YOLOv8-Nano dust & debris localizer (Triggered ONLY if Stage 1 detects contamination).

Usage:
    python pipeline_execution.py                     # Interactive file picker
    python pipeline_execution.py --camera            # Live camera / Pi camera feed
    python pipeline_execution.py --source test.mp4   # Process specific video or image
    python pipeline_execution.py --mobilenet-thresh 0.20  # Calibrated for 95%+ contamination recall
    python pipeline_execution.py --headless          # Edge mode: run without cv2 GUI windows
"""
import argparse
import json
import os
import sys
import time
from pathlib import Path
from typing import Optional, Tuple, Dict, Any

os.environ.setdefault("YOLO_CONFIG_DIR", str(Path(".ultralytics").resolve()))

import cv2
import numpy as np
import torch
from torchvision import transforms
from ultralytics import YOLO

# ----------------- Configuration & Defaults -----------------
OUT_DIR = Path("demo_output")
WINDOW_NAME = "Solar Sweeper AI - Cascaded Gantry Pipeline (Press Q to exit)"

DEFAULT_MOBILENET_PATH = "mobilenet_binary_traced.pt"
DEFAULT_MOBILENET_PTH = "mobilenet_binary_best.pth"


def resolve_default_yolo() -> str:
    for candidate in (
        "runs/train/solar_nano_opt/weights/best.pt",
        "best_nano.pt",
        "best.pt",
        "yolov8n.pt",
    ):
        if Path(candidate).exists():
            return candidate
    return "yolov8n.pt"


DEFAULT_YOLO_PATH = resolve_default_yolo()

# Mean and Std for ImageNet normalization
IMNET_MEAN = [0.485, 0.456, 0.406]
IMNET_STD = [0.229, 0.224, 0.225]

mobilenet_tf = transforms.Compose([
    transforms.ToPILImage(),
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(IMNET_MEAN, IMNET_STD),
])


class SolarSweeperPipeline:
    def __init__(
        self,
        mobilenet_path: str = DEFAULT_MOBILENET_PATH,
        yolo_path: str = DEFAULT_YOLO_PATH,
        mobilenet_thresh: float = 0.20,
        yolo_conf: float = 0.20,
        device: str = "cpu"
    ):
        self.device = torch.device(device)
        self.mobilenet_thresh = mobilenet_thresh
        self.yolo_conf = yolo_conf

        print(f"[Pipeline] Initializing on device: {self.device}")
        self.stage1_model = self._load_mobilenet(mobilenet_path)
        self.stage2_model = self._load_yolo(yolo_path)
        print(f"[Pipeline] Ready. (MobileNet Contamination Threshold = {self.mobilenet_thresh:.2f})")

    def _load_mobilenet(self, path: str):
        p = Path(path)
        # Try TorchScript first (fastest)
        if p.exists() and p.suffix in {".pt", ".ts"} and "traced" in p.stem:
            print(f"[Stage 1] Loading TorchScript MobileNet: {p}")
            model = torch.jit.load(str(p), map_location=self.device)
            model.eval()
            return model

        # Fallback to standard PyTorch state_dict
        alt = Path(DEFAULT_MOBILENET_PTH)
        weights_to_load = p if p.exists() else alt
        if not weights_to_load.exists():
            raise FileNotFoundError(f"Cannot find MobileNet weights at {path} or {alt}")

        print(f"[Stage 1] Loading PyTorch MobileNet: {weights_to_load}")
        from torchvision import models
        import torch.nn as nn
        model = models.mobilenet_v3_small(weights=None)
        in_feats = model.classifier[-1].in_features
        model.classifier[-1] = nn.Linear(in_feats, 2)
        model.load_state_dict(torch.load(str(weights_to_load), map_location=self.device))
        model.to(self.device).eval()
        return model

    def _load_yolo(self, path: str):
        p = Path(path)
        if not p.exists():
            p = Path("yolov8n.pt")
        print(f"[Stage 2] Loading YOLOv8: {p}")
        return YOLO(str(p))

    def predict_frame(self, frame_bgr: np.ndarray) -> Dict[str, Any]:
        """Runs the two-stage cascaded inference on a single BGR frame."""
        h, w = frame_bgr.shape[:2]
        t0 = time.perf_counter()

        # ----------------- Stage 1: MobileNet Gatekeeper -----------------
        frame_rgb = cv2.cvtColor(frame_bgr, cv2.COLOR_BGR2RGB)
        tensor = mobilenet_tf(frame_rgb).unsqueeze(0).to(self.device)

        t_s1_start = time.perf_counter()
        with torch.no_grad():
            logits = self.stage1_model(tensor)
            probs = torch.softmax(logits, dim=1)[0]
            prob_clean = float(probs[0].item())
            prob_contam = float(probs[1].item())
        t_s1 = (time.perf_counter() - t_s1_start) * 1000

        is_contaminated = prob_contam >= self.mobilenet_thresh

        detections = []
        t_s2 = 0.0
        annotated_frame = frame_bgr.copy()

        # ----------------- Stage 2: YOLO Localizer (Conditional) -----------------
        if is_contaminated:
            t_s2_start = time.perf_counter()
            results = self.stage2_model.predict(
                frame_bgr,
                conf=self.yolo_conf,
                verbose=False,
                save=False,
                project=str(Path("runs/pipeline").resolve())
            )
            t_s2 = (time.perf_counter() - t_s2_start) * 1000

            r = results[0]
            annotated_frame = r.plot()
            for box in r.boxes:
                cls_id = int(box.cls[0].item())
                cls_name = r.names.get(cls_id, str(cls_id))
                conf = float(box.conf[0].item())
                xyxy = box.xyxy[0].tolist()
                cx, cy, bw, bh = box.xywhn[0].tolist()
                detections.append({
                    "class": cls_name,
                    "confidence": conf,
                    "box_xyxy": xyxy,
                    "center_xy_norm": [round(cx, 4), round(cy, 4)],
                    "size_wh_norm": [round(bw, 4), round(bh, 4)],
                })

        total_latency = (time.perf_counter() - t0) * 1000

        # Construct gantry telemetry
        gantry_action = "ACTIVATE_CLEANER_BRUSH" if is_contaminated else "CRUISE_FORWARD"

        return {
            "is_contaminated": is_contaminated,
            "prob_clean": prob_clean,
            "prob_contam": prob_contam,
            "stage1_latency_ms": t_s1,
            "stage2_latency_ms": t_s2,
            "total_latency_ms": total_latency,
            "detections": detections,
            "gantry_action": gantry_action,
            "annotated_frame": annotated_frame,
        }

    def render_hud(self, frame: np.ndarray, info: Dict[str, Any], fps: float) -> np.ndarray:
        """Draws a clean, non-overlapping heads-up telemetry HUD for Gantry monitoring."""
        h, w = frame.shape[:2]
        hud = frame.copy()

        banner_h = 76

        # 1. Dark Glassmorphism Header Bar (92% opacity to eliminate background label bleed)
        overlay = hud.copy()
        cv2.rectangle(overlay, (0, 0), (w, banner_h), (14, 16, 22), -1)
        cv2.addWeighted(overlay, 0.92, hud, 0.08, 0, hud)

        # Subtle bottom accent border line (Green if clean, Amber/Orange if contaminated)
        is_contam = info["is_contaminated"]
        accent_color = (0, 110, 255) if is_contam else (0, 180, 80)
        cv2.line(hud, (0, banner_h - 1), (w, banner_h - 1), accent_color, 2)

        # ----------------- ROW 1: Branding (Left) & Telemetry (Right) -----------------
        # Status indicator dot
        dot_color = (0, 220, 100)
        cv2.circle(hud, (16, 21), 4, dot_color, -1, cv2.LINE_AA)
        cv2.putText(hud, "SOLAR SWEEPER AI", (28, 25), cv2.FONT_HERSHEY_DUPLEX, 0.48, (255, 255, 255), 1, cv2.LINE_AA)

        # Right: FPS and stage latency metrics
        s1_ms = info["stage1_latency_ms"]
        s2_ms = info["stage2_latency_ms"]
        tot_ms = info["total_latency_ms"]
        telemetry = f"FPS: {fps:4.1f}  |  S1: {s1_ms:.1f}ms  S2: {s2_ms:.1f}ms  |  Tot: {tot_ms:.1f}ms"
        (tw, _), _ = cv2.getTextSize(telemetry, cv2.FONT_HERSHEY_SIMPLEX, 0.38, 1)
        cv2.putText(hud, telemetry, (max(w - tw - 14, 260), 25), cv2.FONT_HERSHEY_SIMPLEX, 0.38, (185, 190, 200), 1, cv2.LINE_AA)

        # ----------------- ROW 2: Three Clean Segmented Badges -----------------
        pill_y = 38
        pill_h = 26
        font_scale = 0.40 if w >= 640 else 0.35

        # Badge 1: Stage 1 MobileNet Screening
        if is_contam:
            s1_text = f"CONTAMINATED {info['prob_contam']*100:.1f}%"
            s1_bg = (25, 25, 140)       # Deep Crimson BGR
            s1_border = (45, 45, 230)   # Bright Red
            s1_fg = (255, 255, 255)
        else:
            s1_text = f"CLEAN {info['prob_clean']*100:.1f}%"
            s1_bg = (18, 75, 25)        # Dark Forest Green
            s1_border = (35, 175, 55)   # Bright Green
            s1_fg = (255, 255, 255)

        (b1_tw, _), _ = cv2.getTextSize(s1_text, cv2.FONT_HERSHEY_DUPLEX, font_scale, 1)
        b1_w = b1_tw + 16
        b1_x = 14
        cv2.rectangle(hud, (b1_x, pill_y), (b1_x + b1_w, pill_y + pill_h), s1_bg, -1)
        cv2.rectangle(hud, (b1_x, pill_y), (b1_x + b1_w, pill_y + pill_h), s1_border, 1, cv2.LINE_AA)
        cv2.putText(hud, s1_text, (b1_x + 8, pill_y + 18), cv2.FONT_HERSHEY_DUPLEX, font_scale, s1_fg, 1, cv2.LINE_AA)

        # Badge 2: Stage 2 YOLO Status
        b2_x = b1_x + b1_w + 10
        boxes_n = len(info["detections"])
        if is_contam:
            s2_text = f"YOLO: {boxes_n} DETECTED"
            s2_bg = (55, 40, 18)
            s2_border = (220, 150, 30)
            s2_fg = (255, 225, 130)
        else:
            s2_text = "YOLO: BYPASSED"
            s2_bg = (28, 30, 36)
            s2_border = (65, 70, 80)
            s2_fg = (155, 160, 170)

        (b2_tw, _), _ = cv2.getTextSize(s2_text, cv2.FONT_HERSHEY_DUPLEX, font_scale, 1)
        b2_w = b2_tw + 16
        cv2.rectangle(hud, (b2_x, pill_y), (b2_x + b2_w, pill_y + pill_h), s2_bg, -1)
        cv2.rectangle(hud, (b2_x, pill_y), (b2_x + b2_w, pill_y + pill_h), s2_border, 1, cv2.LINE_AA)
        cv2.putText(hud, s2_text, (b2_x + 8, pill_y + 18), cv2.FONT_HERSHEY_DUPLEX, font_scale, s2_fg, 1, cv2.LINE_AA)

        # Badge 3: Gantry Actuator Command (Right-aligned, zero collision)
        if is_contam:
            gantry_text = "GANTRY: CLEANER ON"
            g_bg = (18, 60, 155)
            g_border = (30, 115, 245)
            g_fg = (255, 255, 255)
        else:
            gantry_text = "GANTRY: CRUISE"
            g_bg = (20, 65, 30)
            g_border = (45, 145, 60)
            g_fg = (230, 255, 230)

        (g_tw, _), _ = cv2.getTextSize(gantry_text, cv2.FONT_HERSHEY_DUPLEX, font_scale, 1)
        b3_w = g_tw + 16
        b3_x = max(w - b3_w - 14, b2_x + b2_w + 10)
        cv2.rectangle(hud, (b3_x, pill_y), (b3_x + b3_w, pill_y + pill_h), g_bg, -1)
        cv2.rectangle(hud, (b3_x, pill_y), (b3_x + b3_w, pill_y + pill_h), g_border, 1, cv2.LINE_AA)
        cv2.putText(hud, gantry_text, (b3_x + 8, pill_y + 18), cv2.FONT_HERSHEY_DUPLEX, font_scale, g_fg, 1, cv2.LINE_AA)

        return hud


# ----------------- Execution Runners -----------------

def run_image(pipeline: SolarSweeperPipeline, img_path: Path, out_dir: Path, show_gui: bool):
    frame = cv2.imread(str(img_path))
    if frame is None:
        print(f"Error loading image: {img_path}")
        return

    info = pipeline.predict_frame(frame)
    annotated = pipeline.render_hud(info["annotated_frame"], info, fps=1000.0 / max(info["total_latency_ms"], 1e-3))

    out_file = out_dir / f"{img_path.stem}_cascade{img_path.suffix}"
    cv2.imwrite(str(out_file), annotated)
    print(f"[{img_path.name}] Contam={info['is_contaminated']} (p={info['prob_contam']:.2f}) | "
          f"Boxes={len(info['detections'])} | Saved -> {out_file}")

    if show_gui:
        cv2.imshow(WINDOW_NAME, annotated)
        cv2.waitKey(0)
        cv2.destroyAllWindows()


def run_video(pipeline: SolarSweeperPipeline, video_path: Path, out_dir: Path, show_gui: bool, json_log_path: Optional[Path] = None):
    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        print(f"Error opening video: {video_path}")
        return

    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    out_file = out_dir / f"{video_path.stem}_cascade.mp4"
    writer = cv2.VideoWriter(str(out_file), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))

    frame_count = 0
    yolo_triggers = 0
    t_start = time.time()
    log_f = json_log_path.open("w", encoding="utf-8") if json_log_path else None

    print(f"Processing video: {video_path.name} (Press Q in window to stop)")
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            info = pipeline.predict_frame(frame)
            if info["is_contaminated"]:
                yolo_triggers += 1
            if log_f:
                log_f.write(_serialize_event(frame_count, info) + "\n")

            elapsed = max(time.time() - t_start, 1e-6)
            curr_fps = frame_count / elapsed if frame_count > 0 else fps
            hud_frame = pipeline.render_hud(info["annotated_frame"], info, fps=curr_fps)

            writer.write(hud_frame)
            frame_count += 1

            if show_gui:
                cv2.imshow(WINDOW_NAME, hud_frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    print("Stopped by user.")
                    break
    finally:
        if log_f:
            log_f.close()
        cap.release()
        writer.release()
        if show_gui:
            cv2.destroyAllWindows()

    pct_triggered = (yolo_triggers / max(frame_count, 1)) * 100
    print(f"Done. Processed {frame_count} frames -> Saved {out_file}")
    print(f"YOLO Trigger Rate: {yolo_triggers}/{frame_count} ({pct_triggered:.1f}%)")
    print(f"YOLO Bypassed (Compute Saved): {100 - pct_triggered:.1f}% of frames!")


def _serialize_event(frame_idx: int, info: Dict[str, Any]) -> str:
    return json.dumps({
        "frame": frame_idx,
        "is_contaminated": info["is_contaminated"],
        "prob_contam": round(info["prob_contam"], 4),
        "gantry_action": info["gantry_action"],
        "detections": info["detections"],
        "latency_ms": round(info["total_latency_ms"], 2),
    })


def run_picamera(pipeline: SolarSweeperPipeline, show_gui: bool, json_log_path: Optional[Path] = None):
    """Stream directly from a Raspberry Pi 5 CSI camera via Picamera2."""
    try:
        from picamera2 import Picamera2
    except ImportError as exc:
        raise SystemExit("Picamera2 not installed. On Raspberry Pi OS run: sudo apt install python3-picamera2") from exc

    picam2 = Picamera2()
    config = picam2.create_preview_configuration(main={"size": (640, 480), "format": "RGB888"})
    picam2.configure(config)
    picam2.start()

    # Lock fast shutter (1/500s) to prevent gantry motion blur if supported
    try:
        picam2.set_controls({"ExposureTime": 2000, "AfMode": 0})
    except Exception:
        pass

    print("[PiCamera2] Streaming live. Press 'q' (GUI) or Ctrl+C (headless) to exit.")
    log_f = json_log_path.open("w", encoding="utf-8") if json_log_path else None
    prev_time = time.time()
    frame_idx = 0
    try:
        while True:
            frame_rgb = picam2.capture_array()
            frame_bgr = cv2.cvtColor(frame_rgb, cv2.COLOR_RGB2BGR)
            info = pipeline.predict_frame(frame_bgr)
            if log_f:
                log_f.write(_serialize_event(frame_idx, info) + "\n")
            frame_idx += 1

            curr_time = time.time()
            curr_fps = 1.0 / max(curr_time - prev_time, 1e-6)
            prev_time = curr_time

            if show_gui:
                hud_frame = pipeline.render_hud(info["annotated_frame"], info, fps=curr_fps)
                cv2.imshow(WINDOW_NAME, hud_frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
            else:
                print(f"\rFPS: {curr_fps:4.1f} | Action: {info['gantry_action']} | Boxes: {len(info['detections'])}", end="")
    except KeyboardInterrupt:
        print("\nStopped by user.")
    finally:
        if log_f:
            log_f.close()
        picam2.stop()
        if show_gui:
            cv2.destroyAllWindows()


def run_camera(pipeline: SolarSweeperPipeline, show_gui: bool, json_log_path: Optional[Path] = None):
    cap = cv2.VideoCapture(0)
    if not cap.isOpened():
        raise SystemExit("Could not open camera device (index 0).")

    print("[Camera] Streaming live. Press 'q' to exit.")
    log_f = json_log_path.open("w", encoding="utf-8") if json_log_path else None
    prev_time = time.time()
    frame_idx = 0
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break

            info = pipeline.predict_frame(frame)
            if log_f:
                log_f.write(_serialize_event(frame_idx, info) + "\n")
            frame_idx += 1

            curr_time = time.time()
            curr_fps = 1.0 / max(curr_time - prev_time, 1e-6)
            prev_time = curr_time

            hud_frame = pipeline.render_hud(info["annotated_frame"], info, fps=curr_fps)

            if show_gui:
                cv2.imshow(WINDOW_NAME, hud_frame)
                if cv2.waitKey(1) & 0xFF == ord("q"):
                    break
            else:
                print(f"\rFPS: {curr_fps:4.1f} | Action: {info['gantry_action']} | Boxes: {len(info['detections'])}", end="")
    finally:
        if log_f:
            log_f.close()
        cap.release()
        if show_gui:
            cv2.destroyAllWindows()


def pick_files():
    import tkinter as tk
    from tkinter import filedialog
    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    paths = filedialog.askopenfilenames(
        title="Select solar panel images or videos",
        filetypes=[
            ("Media files", "*.jpg *.jpeg *.png *.bmp *.webp *.mp4 *.avi *.mov *.mkv *.webm"),
            ("Images", "*.jpg *.jpeg *.png *.bmp *.webp"),
            ("Videos", "*.mp4 *.avi *.mov *.mkv *.webm"),
            ("All files", "*.*"),
        ],
    )
    root.destroy()
    return [Path(p) for p in paths]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", help="Path to image, video, or directory")
    ap.add_argument("--camera", action="store_true", help="Run on live USB/OpenCV camera stream")
    ap.add_argument("--picamera", action="store_true", help="Run on Raspberry Pi 5 CSI camera via Picamera2")
    ap.add_argument("--mobilenet", default=DEFAULT_MOBILENET_PATH, help="Path to MobileNet weights")
    ap.add_argument("--yolo", default=DEFAULT_YOLO_PATH, help="Path to YOLO weights")
    ap.add_argument("--mobilenet-thresh", type=float, default=0.20, help="Contamination decision threshold (0.20 calibrated for 95%+ recall)")
    ap.add_argument("--yolo-conf", type=float, default=0.20, help="YOLO confidence threshold")
    ap.add_argument("--json-log", help="Optional path to write per-frame JSONL telemetry for simulation/gantry")
    ap.add_argument("--headless", action="store_true", help="Disable GUI windows (for headless edge/Pi deployment)")
    args = ap.parse_args()

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    pipeline = SolarSweeperPipeline(
        mobilenet_path=args.mobilenet,
        yolo_path=args.yolo,
        mobilenet_thresh=args.mobilenet_thresh,
        yolo_conf=args.yolo_conf,
    )

    show_gui = not args.headless
    json_log_path = Path(args.json_log) if args.json_log else None

    if args.picamera:
        run_picamera(pipeline, show_gui, json_log_path)
        return

    if args.camera:
        run_camera(pipeline, show_gui, json_log_path)
        return

    if args.source:
        src = Path(args.source)
        if not src.exists():
            print(f"Error: source not found: {src}")
            return
        files = list(src.iterdir()) if src.is_dir() else [src]
    else:
        print("Opening file selector...")
        files = pick_files()

    if not files:
        print("No files selected. Exiting.")
        return

    img_exts = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
    vid_exts = {".mp4", ".avi", ".mov", ".mkv", ".webm"}

    for p in files:
        ext = p.suffix.lower()
        if ext in img_exts:
            run_image(pipeline, p, OUT_DIR, show_gui)
        elif ext in vid_exts:
            run_video(pipeline, p, OUT_DIR, show_gui, json_log_path)
        else:
            print(f"Skipping unsupported file: {p.name}")

    print(f"\nAll outputs saved to: {OUT_DIR.resolve()}")


if __name__ == "__main__":
    main()
