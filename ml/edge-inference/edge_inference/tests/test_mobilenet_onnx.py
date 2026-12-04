import cv2
import numpy as np
import onnxruntime as ort

MODEL_PATH = "edge_inference/mobilenet_binary.onnx"

# Load the ONNX model
session = ort.InferenceSession(MODEL_PATH)

# Use one frame from your existing video
video_path = "Debris.mp4"

cap = cv2.VideoCapture(video_path)

if not cap.isOpened():
    raise RuntimeError("Could not open Debris.mp4")

ret, frame = cap.read()
cap.release()

if not ret:
    raise RuntimeError("Could not read a frame from Debris.mp4")

print("Frame captured:", frame.shape)

# MobileNet expects 224 x 224
image = cv2.resize(frame, (224, 224))

# OpenCV gives BGR; the model expects RGB
image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)

# Convert 0-255 pixels → 0-1
image = image.astype(np.float32) / 255.0

# ImageNet normalization
mean = np.array([0.485, 0.456, 0.406], dtype=np.float32)
std = np.array([0.229, 0.224, 0.225], dtype=np.float32)

image = (image - mean) / std

# HWC → CHW
image = np.transpose(image, (2, 0, 1))

# Add batch dimension
image = np.expand_dims(image, axis=0)

print("Input shape:", image.shape)

# Run ONNX inference
output = session.run(
    None,
    {"input": image}
)[0]

print("Raw model output:", output)

# Convert logits → probabilities
exp_output = np.exp(output - np.max(output))
probabilities = exp_output / exp_output.sum(axis=1, keepdims=True)

print("Probabilities:", probabilities)

print("Prediction:", np.argmax(probabilities))