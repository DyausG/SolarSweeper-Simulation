from ultralytics import YOLO
import os

MODEL_PATH = "best_nano.pt"
OUTPUT_DIR = "edge_inference"

print("Loading YOLO model...")

model = YOLO(MODEL_PATH)

print("Exporting YOLO to ONNX...")

os.makedirs(OUTPUT_DIR, exist_ok=True)

model.export(
    format="onnx",
    imgsz=640,
    opset=17,
)

print("Done!")