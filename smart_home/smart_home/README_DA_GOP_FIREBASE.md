# Smart Home - bản đã gộp web_login vào smart_home

## Cấu trúc chính
- `smarthome_final/app.py`: Flask chính, giữ nhận diện khuôn mặt, live camera, Telegram, Serial ESP32 và thêm đồng bộ Firebase.
- `smarthome_final/templates/indexlogin.html`: trang đăng nhập từ web_login.
- `smarthome_final/templates/overview.html`: trang tổng quan từ web_login.
- `smarthome_final/templates/dashboard.html`: dashboard mới, dùng API của app.py chính.
- `smarthome_final/templates/home.html`: giao diện cũ của smart_home, vẫn giữ lại tại `/home`.
- `smarthome_final/static/styles.css`, `dashboard.js`, `images/`: tài nguyên web_login đã đưa vào project chính.
- `main/main.ino`: code ESP32/Arduino chính của mô hình thật, giữ nguyên giao tiếp Serial với Python.

## Chạy web chính
Mở terminal trong thư mục `smart_home/smarthome_final`, sau đó chạy:

```bash
python app.py
```

Mở trình duyệt:

```text
http://127.0.0.1:5000/
```

Tài khoản đăng nhập hiện tại trong file HTML:

```text
User: Admin
Pass: 12112005
```

## Cấu hình Firebase
Trong `smarthome_final/app.py`, tìm phần:

```python
FIREBASE_DATABASE_URL = os.environ.get("FIREBASE_DATABASE_URL", "").strip().rstrip("/")
FIREBASE_AUTH = os.environ.get("FIREBASE_AUTH", "").strip()
FIREBASE_ROOT = "SmartHome"
```

Có 2 cách cấu hình:

### Cách 1: điền trực tiếp trong app.py
Ví dụ:

```python
FIREBASE_DATABASE_URL = "https://TEN_PROJECT-default-rtdb.asia-southeast1.firebasedatabase.app"
FIREBASE_AUTH = ""
```

### Cách 2: dùng biến môi trường
PowerShell:

```powershell
$env:FIREBASE_DATABASE_URL="https://TEN_PROJECT-default-rtdb.asia-southeast1.firebasedatabase.app"
python app.py
```

Nếu Firebase rules đang để test `.read/.write = true`, có thể để `FIREBASE_AUTH` rỗng.

## Cây Firebase dùng trong bản này

```text
SmartHome
├── devices
│   ├── light: true/false
│   ├── fan: true/false
│   └── door: true/false
├── logs
│   └── auto id
└── status
    ├── authorized
    ├── temperature
    ├── fan_control_allowed
    ├── light_sensor
    ├── pir_inside
    ├── pir_outside
    └── updatedAt
```

## Luồng hoạt động
1. Web bấm bật/tắt đèn/quạt/cửa.
2. `app.py` gửi lệnh Serial xuống ESP32: `LIGHT_ON`, `FAN_ON`, `OPEN`, ...
3. `app.py` cập nhật Firebase `SmartHome/devices`.
4. ESP32 gửi trạng thái cảm biến/nhiệt độ về Python qua Serial.
5. `app.py` cập nhật Firebase `SmartHome/status`.
6. Nếu bạn đổi `SmartHome/devices` trực tiếp trên Firebase Console, `app.py` sẽ đọc thay đổi và gửi lệnh xuống phần cứng.

## Lưu ý
- Nếu không cấu hình Firebase URL, app vẫn chạy local với phần cứng qua Serial như bản cũ.
- `SERIAL_PORT = "COM7"` trong `app.py`; nếu máy bạn dùng cổng khác thì sửa lại.
- Nên chạy `app.py` từ đúng thư mục `smarthome_final` để load được `embeddings.npy` và `names.npy`.
