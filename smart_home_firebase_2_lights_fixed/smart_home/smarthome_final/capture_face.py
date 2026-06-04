import cv2
import os
import torch
from facenet_pytorch import MTCNN

# ===== CONFIG =====
PERSON_NAME = input("Nhập tên (thu / thong): ").lower()
SAVE_DIR = f"dataset/{PERSON_NAME}"
TOTAL_IMAGES = 80

os.makedirs(SAVE_DIR, exist_ok=True)

device = "cuda" if torch.cuda.is_available() else "cpu"

mtcnn = MTCNN(
    image_size=160,
    margin=20,
    device=device
)

cap = cv2.VideoCapture(0)

count = len(os.listdir(SAVE_DIR))

print(f"📸 Bắt đầu chụp ảnh cho {PERSON_NAME}")
print(f"📂 Đã có {count} ảnh")

while True:

    ret, frame = cap.read()
    if not ret:
        break

    frame = cv2.flip(frame, 1)

    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)

    boxes, _ = mtcnn.detect(rgb)

    if boxes is not None:

        for box in boxes:

            x1, y1, x2, y2 = map(int, box)

            face = frame[y1:y2, x1:x2]

            if face.size == 0:
                continue

            face = cv2.resize(face, (160,160))

            filename = f"{SAVE_DIR}/img_{count:03d}.jpg"
            cv2.imwrite(filename, face)

            count += 1

            cv2.rectangle(frame,(x1,y1),(x2,y2),(0,255,0),2)

            cv2.putText(frame,
                        f"{PERSON_NAME} {count}/{TOTAL_IMAGES}",
                        (x1,y1-10),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.8,
                        (0,255,0),
                        2)

    cv2.imshow("Capture Face Dataset", frame)

    if count >= TOTAL_IMAGES:
        break

    if cv2.waitKey(1) == 27:
        break

cap.release()
cv2.destroyAllWindows()

print("✅ Thu thập dataset xong")