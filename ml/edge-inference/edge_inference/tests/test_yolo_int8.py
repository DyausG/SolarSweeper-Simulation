import cv2
import numpy as np
import onnxruntime as ort

MODEL_PATH = "edge_inference/best_nano_int8.onnx"

print("Loading YOLO INT8 ONNX model...")

session = ort.InferenceSession(MODEL_PATH)

video_path = "Debris.mp4"
cap = cv2.VideoCapture(video_path)

if not cap.isOpened():
    raise RuntimeError("Could not open Debris.mp4")

ret, frame = cap.read()
cap.release()

if not ret:
    raise RuntimeError("Could not read a frame from Debris.mp4")

print("Frame captured:", frame.shape)

image = cv2.resize(frame, (640, 640))
image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
image = image.astype(np.float32) / 255.0

image = np.transpose(image, (2, 0, 1))
image = np.expand_dims(image, axis=0)

print("Input shape:", image.shape)

output = session.run(None, {"images": image})[0]

print("Raw INT8 output shape:", output.shape)
print("First 5 predictions:")
print(output[0, :, :5])