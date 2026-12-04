import cv2
import numpy as np
import onnxruntime as ort

MODEL_PATH = "best_nano.onnx"
CONF_THRESHOLD = 0.20

print("Loading YOLO ONNX...")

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

# -----------------------------
# Preprocess
# -----------------------------

image = cv2.resize(frame, (640, 640))
image = cv2.cvtColor(image, cv2.COLOR_BGR2RGB)
image = image.astype(np.float32) / 255.0

image = np.transpose(image, (2, 0, 1))
image = np.expand_dims(image, axis=0)

print("Input shape:", image.shape)

# -----------------------------
# ONNX inference
# -----------------------------

output = session.run(None, {"images": image})[0]

print("Raw output shape:", output.shape)

# Convert YOLO output from:
# (1, 6, 8400)
#
# to:
# (8400, 6)

predictions = output[0].T

print("Predictions shape:", predictions.shape)

# -----------------------------
# Confidence filtering
# -----------------------------

boxes = []
confidences = []
class_ids = []

for prediction in predictions:

    x, y, w, h = prediction[:4]

    class_scores = prediction[4:]

    class_id = int(np.argmax(class_scores))
    confidence = float(class_scores[class_id])

    if confidence >= CONF_THRESHOLD:

        # Convert from:
        # center_x, center_y, width, height
        #
        # to:
        # top-left-x, top-left-y, width, height

        x1 = float(x - w / 2)
        y1 = float(y - h / 2)

        boxes.append([x1, y1, float(w), float(h)])
        confidences.append(confidence)
        class_ids.append(class_id)

# -----------------------------
# Non-Maximum Suppression
# -----------------------------

indices = cv2.dnn.NMSBoxes(
    boxes,
    confidences,
    CONF_THRESHOLD,
    0.45
)

print()
print("Confidence threshold:", CONF_THRESHOLD)
print("Raw detections:", len(boxes))
print("Detections after NMS:", len(indices))

for i in indices:

    i = int(i)

    print({
        "class_id": class_ids[i],
        "confidence": confidences[i],
        "box": boxes[i]
    })