# Bản fix hiển thị cảm biến và kiểm tra Serial

Đã bổ sung hiển thị LIGHT, PIR trong/ngoài và trạng thái Serial ESP32 trên dashboard.

Lưu ý:
- app.py vẫn dùng COM/Serial để điều khiển ESP32.
- Nếu terminal không hiện `[ESP32 SEND]` khi bấm nút, web chưa gọi được API.
- Nếu terminal có `[ESP32 SEND]` nhưng phần cứng không chạy, kiểm tra COM, baudrate, Arduino Serial Monitor có đang mở không, và code ESP32 có nhận đúng `LIGHT_ON`, `LIGHT_OFF`, `FAN_ON`, `FAN_OFF`.
