import cv2
import numpy as np
import torch
import os
import time
import threading
import requests
import serial
from datetime import datetime
from flask import Flask, render_template, Response, jsonify
from facenet_pytorch import InceptionResnetV1, MTCNN
# ======================
# CONFIG
# ======================

OWNER_NAMES = ["thu", "thong"]

BOT_TOKEN = "8755341491:AAGFYQ6K2OJZ4qJ32sBzYoalEJllzOBFaU4"
CHAT_ID = "7535437796"

SERIAL_PORT = "COM7"
BAUD_RATE = 115200

esp = None

def init_esp32():
    global esp
    try:
        esp = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=1)
        time.sleep(2)
        esp.reset_input_buffer()
        esp.reset_output_buffer()
        print(f"✔ ESP32 CONNECTED {SERIAL_PORT}")
    except Exception as e:
        esp = None
        print("❌ ESP32 ERROR:", e)


ALERT_DIR = "alerts"
os.makedirs(ALERT_DIR, exist_ok=True)

# ======================
# INIT
# ======================

app = Flask(__name__)

device = torch.device("cpu")

mtcnn = MTCNN(keep_all=True, device=device)
model = InceptionResnetV1(pretrained="vggface2").eval().to(device)

embeddings = np.load("embeddings.npy")
names = np.load("names.npy")

camera = cv2.VideoCapture(0)
camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)

frame = None
processed_frame = None

authorized = False
light_on = False
fan_on = False
door_open = False

last_alert_time = 0

current_temp = 0.0
fan_control_allowed = False

# ======================
# FAKE ESP32 MODE
# ======================

def send_command(command):
    global esp

    if esp is None:
        print("[ESP32 OFFLINE]", command)
        return

    try:
        msg = (command + "\n").encode()
        esp.write(msg)
        esp.flush()
        print("[ESP32 SEND]", command)

    except Exception as e:
        print(f"❌ {SERIAL_PORT} ERROR:", e)
        try:
            esp.close()
        except:
            pass
        esp = None

def serial_read_thread():
    global current_temp, fan_control_allowed, fan_on

    while True:
        try:
            if esp is not None and esp.in_waiting:
                line = esp.readline().decode(errors="ignore").strip()

                if not line:
                    continue

                print("[ESP32 RECV]", line)

                if line.startswith("TEMP:"):
                    try:
                        current_temp = float(line.split(":", 1)[1])
                    except:
                        pass

                elif line.startswith("FAN_ALLOWED:"):
                    try:
                        fan_control_allowed = bool(int(line.split(":", 1)[1]))
                    except:
                        pass

                elif line.startswith("FAN_STATE:"):
                    try:
                        fan_on = bool(int(line.split(":", 1)[1]))
                    except:
                        pass

            time.sleep(0.05)

        except Exception as e:
            print("❌ SERIAL READ ERROR:", e)
            time.sleep(1)

# ======================
# TELEGRAM ALERT
# ======================

def send_telegram_alert(image_path):
    url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendPhoto"

    try:
        with open(image_path, "rb") as img:
            requests.post(
                url,
                data={
                    "chat_id": CHAT_ID,
                    "caption": "⚠ PHÁT HIỆN NGƯỜI LẠ"
                },
                files={"photo": img},
                timeout=10
            )
    except Exception as e:
        print("Loi gui Telegram:", e)

# ======================
# FACE RECOGNITION
# ======================

def recognize(face_embedding):
    norm = np.linalg.norm(face_embedding)
    if norm > 0:
        face_embedding = face_embedding / norm

    distances = np.linalg.norm(embeddings - face_embedding, axis=1)
    min_index = np.argmin(distances)

    if distances[min_index] < 0.65:
        return names[min_index]

    return "unknown"

# ======================
# CAMERA THREAD
# ======================

def camera_thread():
    global frame

    while True:
        success, img = camera.read()

        if not success:
            time.sleep(0.05)
            continue

        frame = cv2.flip(img, 1)

# ======================
# AI THREAD
# nhiều người lạ = nhiều khung
# telegram gửi full tất cả khung đỏ
# ======================

def ai_thread():
    global frame, processed_frame
    global authorized, door_open, last_alert_time

    while True:

        if frame is None:
            time.sleep(0.02)
            continue

        img = frame.copy()
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)

        h, w, _ = img.shape
        boxes, _ = mtcnn.detect(rgb)

        authorized = False

        # ảnh dùng để gửi telegram
        telegram_img = img.copy()

        stranger_count = 0

        if boxes is not None:

            for box in boxes:

                try:
                    x1, y1, x2, y2 = map(int, box)

                    x1 = max(0, x1)
                    y1 = max(0, y1)
                    x2 = min(w, x2)
                    y2 = min(h, y2)

                    color = (0, 0, 255)
                    label = "NGUOI LA"
                    is_owner = False

                    # ======================
                    # NHẬN DIỆN
                    # ======================
                    face_tensor = mtcnn.extract(rgb, [box], None)

                    if face_tensor is not None:

                        with torch.no_grad():
                            emb = model(face_tensor[0].unsqueeze(0))

                        emb = emb.cpu().numpy()[0]
                        name = recognize(emb)

                        if name in OWNER_NAMES:

                            is_owner = True
                            authorized = True

                            color = (0, 255, 0)
                            label = f"{name} - CHU NHA"

                            if not door_open:
                                send_command("OPEN")
                                door_open = True

                    # ======================
                    # NGƯỜI LẠ
                    # ======================
                    if not is_owner:
                        stranger_count += 1

                        # vẽ khung đỏ lên ảnh telegram
                        cv2.rectangle(
                            telegram_img,
                            (x1, y1),
                            (x2, y2),
                            (0, 0, 255),
                            2
                        )

                        cv2.putText(
                            telegram_img,
                            "NGUOI LA",
                            (x1, y1 - 10),
                            cv2.FONT_HERSHEY_SIMPLEX,
                            0.8,
                            (0, 0, 255),
                            2
                        )

                    # ======================
                    # LIVE CAMERA
                    # ======================
                    cv2.rectangle(
                        img,
                        (x1, y1),
                        (x2, y2),
                        color,
                        2
                    )

                    cv2.putText(
                        img,
                        label,
                        (x1, y1 - 10),
                        cv2.FONT_HERSHEY_SIMPLEX,
                        0.8,
                        color,
                        2
                    )

                except Exception as e:
                    print("FACE ERROR:", e)

        # ======================
        # GỬI TELEGRAM
        # ======================
        now = time.time()

        if stranger_count > 0 and now - last_alert_time > 10:

            cv2.putText(
                telegram_img,
                f"SO NGUOI LA: {stranger_count}",
                (20, 40),
                cv2.FONT_HERSHEY_SIMPLEX,
                1,
                (0, 0, 255),
                3
            )

            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"{ALERT_DIR}/unknown_{timestamp}.jpg"

            cv2.imwrite(filename, telegram_img)

            threading.Thread(
                target=send_telegram_alert,
                args=(filename,),
                daemon=True
            ).start()

            last_alert_time = now

        processed_frame = img
        time.sleep(0.03)

# ======================
# VIDEO STREAM
# ======================

def gen_frames():
    global processed_frame

    while True:
        if processed_frame is None:
            time.sleep(0.01)
            continue

        ret, buffer = cv2.imencode(".jpg", processed_frame)
        if not ret:
            continue

        frame_bytes = buffer.tobytes()

        yield (
            b'--frame\r\n'
            b'Content-Type: image/jpeg\r\n\r\n' +
            frame_bytes +
            b'\r\n'
        )

# ======================
# ROUTES
# ======================

@app.route("/")
def index():
    return render_template("home.html")
@app.route("/home")
def home():
    return render_template("home.html")

@app.route("/video")
def video():
    return Response(
        gen_frames(),
        mimetype="multipart/x-mixed-replace; boundary=frame"
    )

# ======================
# LIGHT CONTROL
# ======================

@app.route("/toggle_light")
def toggle_light():
    global light_on

    light_on = not light_on

    if light_on:
        send_command("LIGHT_ON")
    else:
        send_command("LIGHT_OFF")

    return jsonify({"light_on": light_on})

# ======================
# FAN CONTROL
# ======================

@app.route("/toggle_fan")
def toggle_fan():
    global fan_on

    # Nhiệt độ trên ngưỡng
    if not fan_control_allowed:
        return jsonify({
            "success": False,
            "message": "Quạt chạy tự động",
            "fan_on": fan_on,
            "temperature": current_temp,
            "fan_control_allowed": fan_control_allowed
        })

    if fan_on:
        send_command("FAN_OFF")
        fan_on = False
    else:
        send_command("FAN_ON")
        fan_on = True

    return jsonify({
        "success": True,
        "fan_on": fan_on,
        "temperature": current_temp,
        "fan_control_allowed": fan_control_allowed
    })

# ======================
# CLOSE DOOR
# ======================

@app.route("/close_door")
def close_door():
    global door_open

    door_open = False
    send_command("CLOSE")

    return jsonify({"door": "closed"})

# ======================
# STATUS
# ======================

@app.route("/status")
def status():
    return jsonify({
        "authorized": authorized,
        "light_on": light_on,
        "fan_on": fan_on,
        "door_open": door_open,
        "temperature": current_temp,
        "fan_control_allowed": fan_control_allowed
    })

# ======================
# MAIN
# ======================

if __name__ == "__main__":

    init_esp32()

    threading.Thread(target=serial_read_thread, daemon=True).start()
    threading.Thread(target=camera_thread, daemon=True).start()
    threading.Thread(target=ai_thread, daemon=True).start()

    app.run(host="0.0.0.0", port=5000, debug=False, use_reloader=False)