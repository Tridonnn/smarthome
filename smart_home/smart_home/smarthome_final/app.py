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

OWNER_NAMES = ["thu", "thong","tri"]

BOT_TOKEN = "8755341491:AAGFYQ6K2OJZ4qJ32sBzYoalEJllzOBFaU4"
CHAT_ID = "7535437796"

SERIAL_PORT = "COM5"
BAUD_RATE = 115200

# ======================
# FIREBASE REALTIME DATABASE
# ======================
# Điền URL database của bạn tại đây hoặc set biến môi trường FIREBASE_DATABASE_URL.
# Ví dụ: https://ten-project-default-rtdb.asia-southeast1.firebasedatabase.app
FIREBASE_DATABASE_URL = 'https://smarthome-d2961-default-rtdb.firebaseio.com'

# Nếu database của bạn cần token/database secret thì điền vào đây hoặc set FIREBASE_AUTH.
# Nếu rules đang để test .read/.write = true thì có thể để trống.
FIREBASE_AUTH = os.environ.get("FIREBASE_AUTH", "").strip()
FIREBASE_ROOT = "SmartHome"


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
# Đèn điều khiển bằng web: INSIDE_LIGHT trên ESP32
web_light_on = False
# Đèn tự động: OUTSIDE_LIGHT chạy theo PIR ngoài + photodiode/LDR
pir_light_on = False
fan_on = False
door_open = False

last_alert_time = 0

current_temp = 0.0
fan_control_allowed = True  # mặc định cho phép bấm quạt; ESP32 sẽ cập nhật lại bằng FAN_ALLOWED
# Giá trị analog từ photodiode/LDR
current_photodiode_value = 0
pir_inside = 0
pir_outside = 0

state_lock = threading.Lock()
last_firebase_devices = {
    "webLight": None,
    "fan": None,
    "door": None
}

# ======================
# FIREBASE HELPERS
# ======================

def firebase_enabled():
    return bool(FIREBASE_DATABASE_URL)

def firebase_url(path):
    path = path.strip("/")
    url = f"{FIREBASE_DATABASE_URL}/{path}.json"
    if FIREBASE_AUTH:
        sep = "&" if "?" in url else "?"
        url += f"{sep}auth={FIREBASE_AUTH}"
    return url

def firebase_request(method, path, data=None, timeout=4):
    if not firebase_enabled():
        return None
    try:
        url = firebase_url(path)
        if method == "GET":
            res = requests.get(url, timeout=timeout)
        elif method == "PUT":
            res = requests.put(url, json=data, timeout=timeout)
        elif method == "PATCH":
            res = requests.patch(url, json=data, timeout=timeout)
        elif method == "POST":
            res = requests.post(url, json=data, timeout=timeout)
        else:
            return None
        res.raise_for_status()
        return res.json() if res.text else None
    except Exception as e:
        print("❌ FIREBASE ERROR:", e)
        return None

def firebase_patch(path, data):
    return firebase_request("PATCH", path, data)

def firebase_put(path, data):
    return firebase_request("PUT", path, data)

def firebase_get(path):
    return firebase_request("GET", path)

def firebase_push_log(action, value=None, source="flask"):
    log_data = {
        "action": action,
        "value": value,
        "source": source,
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    return firebase_request("POST", f"{FIREBASE_ROOT}/logs", log_data)

def firebase_sync_devices(source="flask"):
    # devices chỉ chứa các thiết bị được web điều khiển trực tiếp.
    # Đèn tự động PIR + photodiode nằm riêng ở autoDevices/pirLight.
    with state_lock:
        data = {
            "webLight": bool(web_light_on),
            "fan": bool(fan_on),
            "door": bool(door_open)
        }
    firebase_patch(f"{FIREBASE_ROOT}/devices", data)
    for key, val in data.items():
        last_firebase_devices[key] = val

def firebase_sync_status(source="flask"):
    with state_lock:
        sensors_data = {
            "temperature": round(float(current_temp), 2),
            "photodiode": int(current_photodiode_value),
            "pirInside": bool(pir_inside),
            "pirOutside": bool(pir_outside),
            "updatedAt": int(time.time())
        }
        status_data = {
            "authorized": bool(authorized),
            "fan_control_allowed": bool(fan_control_allowed),
            "serial_connected": bool(esp is not None),
            "firebase_enabled": bool(firebase_enabled()),
            "updatedAt": int(time.time())
        }
        auto_data = {
            "pirLight": bool(pir_light_on),
            "updatedAt": int(time.time())
        }
    firebase_patch(f"{FIREBASE_ROOT}/sensors", sensors_data)
    firebase_patch(f"{FIREBASE_ROOT}/status", status_data)
    firebase_patch(f"{FIREBASE_ROOT}/autoDevices", auto_data)

def apply_device_state(device_name, value, source="firebase"):
    global web_light_on, fan_on, door_open, pir_light_on

    value = bool(value)

    with state_lock:
        if device_name == "webLight":
            web_light_on = value
            command = "LIGHT_ON" if value else "LIGHT_OFF"

        elif device_name == "fan":
            fan_on = value
            command = "FAN_ON" if value else "FAN_OFF"

        elif device_name == "door":
            door_open = value
            command = "OPEN" if value else "CLOSE"

        elif device_name == "pirLight":
            pir_light_on = value
            command = "OUTSIDE_LIGHT_ON" if value else "OUTSIDE_LIGHT_OFF"

        else:
            return

    send_command(command)
    firebase_push_log(device_name, value, source)

def firebase_listener_thread():
    global last_firebase_devices

    last_auto_devices = {
        "pirLight": None
    }

    # Lấy trạng thái Firebase ban đầu
    data = firebase_get(f"{FIREBASE_ROOT}/devices")
    if isinstance(data, dict):
        for key in ("webLight", "fan", "door"):
            last_firebase_devices[key] = bool(data.get(key, False))
        print("[FIREBASE INIT DEVICES]", last_firebase_devices)

    auto_data = firebase_get(f"{FIREBASE_ROOT}/autoDevices")
    if isinstance(auto_data, dict):
        for key in ("pirLight",):
            last_auto_devices[key] = bool(auto_data.get(key, False))
        print("[FIREBASE INIT AUTO]", last_auto_devices)

    while True:
        try:
            # 1. Nghe lệnh web: devices
            data = firebase_get(f"{FIREBASE_ROOT}/devices")

            if isinstance(data, dict):
                for key in ("webLight", "fan", "door"):
                    new_value = bool(data.get(key, False))
                    old_value = last_firebase_devices.get(key)

                    if old_value != new_value:
                        print(f"[FIREBASE CHANGE] {key}: {old_value} -> {new_value}")

                        last_firebase_devices[key] = new_value
                        apply_device_state(key, new_value, source="firebase")

            # 2. Nghe lệnh tự động: autoDevices
            auto_data = firebase_get(f"{FIREBASE_ROOT}/autoDevices")

            if isinstance(auto_data, dict):
                for key in ("pirLight",):
                    new_value = bool(auto_data.get(key, False))
                    old_value = last_auto_devices.get(key)

                    if old_value != new_value:
                        print(f"[FIREBASE AUTO CHANGE] {key}: {old_value} -> {new_value}")

                        last_auto_devices[key] = new_value
                        apply_device_state(key, new_value, source="firebase_auto")

            time.sleep(0.8)

        except Exception as e:
            print("❌ FIREBASE LISTENER ERROR:", e)
            time.sleep(1.5)
# ======================
# SERIAL / ESP32 MODE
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
    global current_temp, fan_control_allowed, fan_on, web_light_on, pir_light_on, current_photodiode_value, pir_inside, pir_outside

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
                        firebase_put(f"{FIREBASE_ROOT}/deviceStates/fan", fan_on)
                    except:
                        pass

                elif line.startswith("WEB_LIGHT:"):
                    try:
                        web_light_on = bool(int(line.split(":", 1)[1]))
                        firebase_put(f"{FIREBASE_ROOT}/deviceStates/webLight", web_light_on)
                    except:
                        pass

                elif line.startswith("PIR_LIGHT:"):
                    try:
                        pir_light_on = bool(int(line.split(":", 1)[1]))
                        firebase_put(f"{FIREBASE_ROOT}/deviceStates/pirLight", pir_light_on)
                    except:
                        pass

                elif line.startswith("PHOTODIODE:") or line.startswith("LIGHT:"):
                    # LIGHT: giữ tương thích với code ESP32 cũ, nhưng Firebase sẽ lưu là sensors/photodiode.
                    try:
                        current_photodiode_value = int(float(line.split(":", 1)[1]))
                    except:
                        pass

                elif line.startswith("IN:"):
                    try:
                        pir_inside = int(line.split(":", 1)[1])
                    except:
                        pass

                elif line.startswith("OUT:"):
                    try:
                        pir_outside = int(line.split(":", 1)[1])
                    except:
                        pass

                firebase_sync_status(source="esp32")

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
                                last_firebase_devices["door"] = True
                                firebase_put(f"{FIREBASE_ROOT}/devices/door", True)
                                firebase_push_log("door", True, source=f"face:{name}")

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
    return render_template("indexlogin.html")

@app.route("/login")
def login():
    return render_template("indexlogin.html")

@app.route("/overview.html")
def overview_page():
    return render_template("overview.html")

@app.route("/dashboard.html")
def dashboard_page():
    return render_template("dashboard.html")

@app.route("/home")
def home():
    # Giao diện cũ của smart_home vẫn được giữ lại để bạn có thể mở khi cần.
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
    with state_lock:
        state = not web_light_on

    firebase_put(f"{FIREBASE_ROOT}/devices/webLight", state)
    firebase_push_log("webLight_request", state, source="web")

    return jsonify({
        "success": True,
        "light_on": state,
        "web_light_on": state
    })
# ======================
# FAN CONTROL
# ======================

@app.route("/toggle_fan")
def toggle_fan():
    if not fan_control_allowed:
        return jsonify({
            "success": False,
            "message": "Quạt chạy tự động",
            "fan_on": fan_on,
            "temperature": current_temp,
            "fan_control_allowed": fan_control_allowed
        })

    with state_lock:
        state = not fan_on

    firebase_put(f"{FIREBASE_ROOT}/devices/fan", state)
    firebase_push_log("fan_request", state, source="web")

    return jsonify({
        "success": True,
        "fan_on": state,
        "temperature": current_temp,
        "fan_control_allowed": fan_control_allowed
    })


@app.route("/open_door")
def open_door():
    firebase_put(f"{FIREBASE_ROOT}/devices/door", True)
    firebase_push_log("door_request", True, source="web")

    return jsonify({
        "door": "opened",
        "door_open": True
    })

# ======================
# CLOSE DOOR
# ======================

@app.route("/close_door")
def close_door():
    firebase_put(f"{FIREBASE_ROOT}/devices/door", False)
    firebase_push_log("door_request", False, source="web")

    return jsonify({
        "door": "closed",
        "door_open": False
    })
# ======================
# STATUS
# ======================

@app.route("/status")
def status():
    #firebase_sync_status(source="web_status")
    return jsonify({
        "authorized": authorized,
        "light_on": web_light_on,              # giữ tên cũ cho dashboard.js
        "web_light_on": web_light_on,          # đèn điều khiển bằng web
        "pir_light_on": pir_light_on,          # đèn tự động PIR + photodiode
        "fan_on": fan_on,
        "door_open": door_open,
        "temperature": current_temp,
        "fan_control_allowed": fan_control_allowed,
        "light_sensor": current_photodiode_value,  # giữ tên cũ cho dashboard.js
        "photodiode": current_photodiode_value,
        "pir_inside": pir_inside,
        "pir_outside": pir_outside,
        "serial_connected": esp is not None,
        "firebase_enabled": firebase_enabled()
    })


PHOTODIODE_DARK_THRESHOLD = 2800
OUTSIDE_LIGHT_OFF_DELAY = 10  # giây

last_outside_motion_time = 0
last_auto_pir_light_command = None

def auto_outside_light_thread():
    global last_outside_motion_time
    global last_auto_pir_light_command

    while True:
        try:
            now = time.time()

            with state_lock:
                pir_detected = bool(pir_outside)
                light_value = int(current_photodiode_value)

            # Theo code ESP32 của bạn:
            # light_value > 2800 nghĩa là trời tối
            is_dark = light_value > PHOTODIODE_DARK_THRESHOLD

            # Nếu PIR ngoài phát hiện người thì cập nhật thời điểm phát hiện gần nhất
            if pir_detected:
                last_outside_motion_time = now

            # Giữ trạng thái "có người" thêm OUTSIDE_LIGHT_OFF_DELAY giây
            motion_recent = (now - last_outside_motion_time) <= OUTSIDE_LIGHT_OFF_DELAY

            # Điều kiện bật đèn ngoài:
            # trời tối + vừa có người trong vòng 10 giây gần đây
            should_turn_on = is_dark and motion_recent

            # Chỉ ghi Firebase khi trạng thái mong muốn thay đổi
            if last_auto_pir_light_command is None or last_auto_pir_light_command != should_turn_on:
                last_auto_pir_light_command = should_turn_on

                firebase_put(f"{FIREBASE_ROOT}/autoDevices/pirLight", should_turn_on)
                firebase_push_log("pirLight_auto_request", should_turn_on, source="auto_logic")

                print(
                    "[AUTO OUTSIDE LIGHT]",
                    "ON" if should_turn_on else "OFF",
                    "| PIR:", pir_detected,
                    "| motion_recent:", motion_recent,
                    "| photodiode:", light_value,
                    "| dark:", is_dark
                )

            time.sleep(0.5)

        except Exception as e:
            print("❌ AUTO OUTSIDE LIGHT ERROR:", e)
            time.sleep(1)
# ======================
# MAIN
# ======================

if __name__ == "__main__":

    init_esp32()

    if firebase_enabled():
        firebase_sync_status(source="startup")
        threading.Thread(target=firebase_listener_thread, daemon=True).start()
        print("✔ FIREBASE CONNECTED", FIREBASE_DATABASE_URL)
    else:
        print("⚠ FIREBASE_DATABASE_URL chưa được cấu hình, app vẫn chạy local/Serial.")

    threading.Thread(target=serial_read_thread, daemon=True).start()
    threading.Thread(target=camera_thread, daemon=True).start()
    threading.Thread(target=ai_thread, daemon=True).start()
    threading.Thread(target=auto_outside_light_thread, daemon=True).start()

    app.run(host="0.0.0.0", port=5000, debug=False, use_reloader=False)