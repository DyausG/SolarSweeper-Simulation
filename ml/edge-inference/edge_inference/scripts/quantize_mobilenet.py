from onnxruntime.quantization import quantize_dynamic, QuantType
from pathlib import Path

INPUT_MODEL = Path("edge_inference/mobilenet_binary.onnx")
OUTPUT_MODEL = Path("edge_inference/mobilenet_binary_int8.onnx")

print("Loading MobileNet ONNX model...")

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
print(f"Original model size: {INPUT_MODEL.stat().st_size / (1024 * 1024):.2f} MB")
print(f"INT8 model size: {OUTPUT_MODEL.stat().st_size / (1024 * 1024):.2f} MB")