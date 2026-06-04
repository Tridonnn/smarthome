import os
import cv2
import torch
import numpy as np
from facenet_pytorch import MTCNN, InceptionResnetV1

device = "cuda" if torch.cuda.is_available() else "cpu"

mtcnn = MTCNN(
    image_size=160,
    margin=20,
    min_face_size=80,
    device=device
)

model = InceptionResnetV1(
    pretrained="vggface2"
).eval().to(device)

dataset_dir = "dataset"
embeddings = []
names = []

print("🔍 Dang tao embeddings...")

for person_name in os.listdir(dataset_dir):
    person_path = os.path.join(dataset_dir, person_name)
    if not os.path.isdir(person_path):
        continue

    for img_name in os.listdir(person_path):
        img_path = os.path.join(person_path, img_name)

        img = cv2.imread(img_path)
        if img is None:
            continue

        img_rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        face = mtcnn(img_rgb)

        if face is None:
            continue

        with torch.no_grad():
            emb = model(face.unsqueeze(0).to(device))
            emb = emb.cpu().numpy()[0]
            emb = emb / np.linalg.norm(emb)  # ⭐ RẤT QUAN TRỌNG

        embeddings.append(emb)
        names.append(person_name)

print(f"✔ Tong so embedding: {len(embeddings)}")

np.save("embeddings.npy", np.array(embeddings))
np.save("names.npy", np.array(names))

print("✅ Da luu embeddings.npy va names.npy")
