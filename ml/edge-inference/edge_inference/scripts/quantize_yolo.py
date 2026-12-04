from onnxruntime.quantization import quantize_dynamic, QuantType
from pathlib import Path

INPUT_MODEL = Path("best_nano.onnx")
OUTPUT_MODEL = Path("edge_inference/best_nano_int8.onnx")

print("Loading YOLO ONNX model...")

if not INPUT_MODEL.exists():
    raise FileNotFoundError(f"Could not find: {INPUT_MODEL}")

print("Starting INT8 quantization...")

quantize_dynamic(
    model_input=str(INPUT_MODEL),
    model_output=str(OUTPUT_MODEL),
    weight_type=QuantType.QInt8,
)

print()
print("INT8 quantization complete!")
print(f"Saved to: {OUTPUT_MODEL}")

print()
print(
    f"Original model size: "
    f"{INPUT_MODEL.stat().st_size / (1024 * 1024):.2f} MB"
)

print(
    f"INT8 model size: "
    f"{OUTPUT_MODEL.stat().st_size / (1024 * 1024):.2f} MB"
)