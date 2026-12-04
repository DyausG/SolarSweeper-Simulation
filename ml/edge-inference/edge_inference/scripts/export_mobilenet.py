import torch
import os

MODEL_PATH = "mobilenet_binary_traced.pt"
OUTPUT_PATH = "edge_inference/mobilenet_binary.onnx"

print("Loading MobileNet...")

model = torch.jit.load(MODEL_PATH, map_location="cpu")
model.eval()

print("Creating dummy input...")

dummy_input = torch.randn(1, 3, 224, 224)

print("Exporting to ONNX...")

os.makedirs("edge_inference", exist_ok=True)

torch.onnx.export(
    model,
    dummy_input,
    OUTPUT_PATH,
    input_names=["input"],
    output_names=["logits"],
    opset_version=17,
    dynamo=False,
)

print(f"Done! Saved to: {OUTPUT_PATH}")