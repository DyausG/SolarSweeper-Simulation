import cv2
import torch
from torchvision import transforms

MODEL_PATH = "mobilenet_binary_traced.pt"
VIDEO_PATH = "Debris.mp4"

IMNET_MEAN = [0.485, 0.456, 0.406]
IMNET_STD = [0.229, 0.224, 0.225]

mobilenet_tf = transforms.Compose([
    transforms.ToPILImage(),
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(IMNET_MEAN, IMNET_STD),
])

print("Loading original MobileNet...")

model = torch.jit.load(MODEL_PATH, map_location="cpu")
model.eval()

cap = cv2.VideoCapture(VIDEO_PATH)

ret, frame = cap.read()

if not ret:
    raise RuntimeError("Could not read video frame.")

frame_rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

tensor = mobilenet_tf(frame_rgb).unsqueeze(0)

with torch.no_grad():
    logits = model(tensor)
    probs = torch.softmax(logits, dim=1)[0]

prob_clean = float(probs[0].item())
prob_contam = float(probs[1].item())

print()
print("Original Python MobileNet")
print("-------------------------")
print(f"Clean probability: {prob_clean}")
print(f"Contamination probability: {prob_contam}")

if prob_contam >= 0.20:
    print("Result: CONTAMINATED")
else:
    print("Result: CLEAN")

cap.release()