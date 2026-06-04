# Sửa cấu trúc Firebase cho 2 đèn

Cấu trúc mới tách rõ:

- `SmartHome/devices/webLight`: đèn điều khiển bằng web, tương ứng `INSIDE_LIGHT` trên ESP32.
- `SmartHome/autoDevices/pirLight`: đèn tự động theo PIR ngoài + photodiode, tương ứng `OUTSIDE_LIGHT` trên ESP32. Web chỉ hiển thị, không điều khiển node này.
- `SmartHome/sensors/photodiode`: giá trị analog cảm biến sáng.
- `SmartHome/sensors/pirInside`, `SmartHome/sensors/pirOutside`: trạng thái 2 PIR.

Node cũ `SmartHome/devices/light` không dùng nữa vì dễ nhầm 2 đèn.

## Cách cập nhật Firebase

1. Vào Firebase Realtime Database.
2. Xóa hoặc bỏ qua node cũ `SmartHome/devices/light`.
3. Import file `firebase_structure_import.json`, hoặc tạo thủ công các node:

```json
{
  "SmartHome": {
    "devices": {
      "webLight": false,
      "fan": false,
      "door": false
    },
    "autoDevices": {
      "pirLight": false
    },
    "sensors": {
      "temperature": 0,
      "photodiode": 0,
      "pirInside": false,
      "pirOutside": false
    }
  }
}
```

## Lưu ý

Sau khi cập nhật bản này, cần upload lại `smart_home/main/main.ino` vào ESP32 để ESP32 gửi đúng các dòng:

```text
WEB_LIGHT:1
PIR_LIGHT:0
PHOTODIODE:2500
IN:1
OUT:0
TEMP:28.50
FAN_ALLOWED:1
FAN_STATE:0
```
