import cv2
import numpy as np
import onnxruntime as ort

VIDEO_PATH = "Debris.mp4"
MODEL_PATH = "edge_inference/mobilenet_binary_v2.onnx"

MEAN = np.array([0.485, 0.456, 0.406], dtype=np.float32)
STD = np.array([0.229, 0.224, 0.225], dtype=np.float32)

print("Loading FP32 MobileNet ONNX...")

session = ort.InferenceSession(
    MODEL_PATH,
    providers=["CPUExecutionProvider"]
)

cap = cv2.VideoCapture(VIDEO_PATH)
ret, frame = cap.read()

if not ret:
    raise RuntimeError("Could not read video frame.")

frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

image = cv2.resize(frame_rgb, (224, 224))
image = image.astype(np.float32) / 255.0

image = (image - MEAN) / STD

image = np.transpose(image, (2, 0, 1))
image = np.expand_dims(image, axis=0)

output = session.run(
    ["logits"],
    {"input": image}
)[0]

exp = np.exp(output - np.max(output, axis=1, keepdims=True))
probs = exp / np.sum(exp, axis=1, keepdims=True)

prob_clean = float(probs[0][0])
prob_contam = float(probs[0][1])

print()
print("FP32 ONNX MobileNet")
print("-------------------")
print(f"Clean probability: {prob_clean}")
print(f"Contamination probability: {prob_contam}")

if prob_contam >= 0.20:
    print("Result: CONTAMINATED")
else:
    print("Result: CLEAN")

cap.release()