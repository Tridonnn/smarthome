

```mermaid
sequenceDiagram
    actor User as Người dùng
    participant Web as Giao diện web
    participant Flask as Flask/Python
    participant AI as AI nhận diện
    participant Cam as Camera
    participant ESP as ESP32
    participant TG as Telegram

    par Nhận diện khuôn mặt
        Cam->>Flask: Gửi frame
        Flask->>AI: Nhận diện khuôn mặt
        alt Chủ nhà
            AI-->>Flask: Nhận diện đúng
            Flask->>ESP: OPEN
        else Người lạ
            AI-->>Flask: Unknown
            Flask->>TG: Gửi ảnh cảnh báo
        end
    and Điều khiển từ web
        User->>Web: Bật/tắt đèn, quạt, đóng cửa
        Web->>Flask: Gửi request
        alt Đèn
            Flask->>ESP: LIGHT_ON / LIGHT_OFF
        else Quạt
            Flask->>ESP: FAN_ON / FAN_OFF
        else Cửa
            Flask->>ESP: CLOSE
        end
    end

    ESP-->>Flask: TEMP, FAN_ALLOWED, FAN_STATE
    Flask-->>Web: Cập nhật trạng thái hệ thống