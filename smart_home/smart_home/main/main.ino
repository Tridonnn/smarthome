#include <DHT.h>
#include <ESP32Servo.h>

#define DHTPIN 5
#define DHTTYPE DHT22

// PIR
#define PIR_OUTSIDE 27
#define PIR_INSIDE 26

// Photodiode / LDR
#define LIGHT_SENSOR 34

// Đèn ngoài (auto)
#define OUTSIDE_LIGHT 23

// Đèn trong nhà (web python)
#define INSIDE_LIGHT 22

// Relay quạt (ACTIVE LOW)
#define RELAY_FAN 19

// Servo cửa
#define SERVO_PIN 18

Servo doorServo;
DHT dht(DHTPIN, DHTTYPE);

// Ngưỡng
#define LIGHT_THRESHOLD 2800
#define TEMP_THRESHOLD 38

// Thời gian tắt khi không có người
#define OFF_DELAY 10000

// ===== BIT MASK =====
#define PIR_OUTSIDE_BIT 0x01
#define PIR_INSIDE_BIT  0x02
#define DARK_BIT        0x04
#define HOT_BIT         0x08

unsigned long lastOutsideMotion;
unsigned long lastInsideMotion;
unsigned long lastStatusSend = 0;

// trạng thái đèn trong nhà (web)
bool insideLightState = false;

// trạng thái đèn ngoài tự động PIR + photodiode
bool outsideAutoLightState = false;

// trạng thái quạt điều khiển từ web
bool webFanState = false;
bool fanWebAllowed = false;

// nhiệt độ hiện tại
float currentTemp = 0.0;

int lastPirOutside = -1;
int lastPirInside  = -1;
int lastLightValue = -1;
float lastTempSent = -1000.0;
bool lastFanAllowed = false;
bool firstSend = true;

// ===== PIR NGOÀI =====
uint8_t readPirOutside() {
  static int stableCount = 0;
  int OUT = digitalRead(PIR_OUTSIDE);

  if (OUT == HIGH) stableCount++;
  else stableCount = 0;

  if (stableCount >= 3) return PIR_OUTSIDE_BIT;
  return 0;
}

// ===== PIR TRONG =====
uint8_t readPirInside() {
  static int stableCount = 0;
  int IN = digitalRead(PIR_INSIDE);

  if (IN == HIGH) stableCount++;
  else stableCount = 0;

  if (stableCount >= 3) return PIR_INSIDE_BIT;
  return 0;
}

// ===== ÁNH SÁNG =====
uint8_t readLight() {
  int lightValue = analogRead(LIGHT_SENSOR);

  if (lightValue > LIGHT_THRESHOLD)
    return DARK_BIT;

  return 0;
}

// ===== NHIỆT ĐỘ =====
uint8_t readTemperature() {
  float temp = dht.readTemperature();

  if (isnan(temp))
    return 0;

  currentTemp = temp;
  fanWebAllowed = (temp < TEMP_THRESHOLD);

  if (temp >= TEMP_THRESHOLD)
    return HOT_BIT;

  return 0;
}

// ===== GỬI TRẠNG THÁI CHO PYTHON =====
void sendStatusToPython(bool fanActualState) {
  static float lastTempStatus = -1000.0;
  static int lastFanState = -1;
  static int lastFanAllowedStatus = -1;
  static int lastIN = -1;
  static int lastOUT = -1;
  static int lastLight = -1;
  static int lastWebLight = -1;
  static int lastPirLight = -1;
  int lightValue = analogRead(LIGHT_SENSOR);
  int currentIN = digitalRead(PIR_INSIDE);
  int currentOUT = digitalRead(PIR_OUTSIDE);

  if (firstSend || currentIN != lastIN) {
    Serial.print("IN:");
    Serial.println(currentIN);
    lastIN = currentIN;
  }

  if (firstSend || currentOUT != lastOUT) {
    Serial.print("OUT:");
    Serial.println(currentOUT);
    lastOUT = currentOUT;
  }

  if (firstSend || abs(currentTemp - lastTempStatus) >= 0.2) {
    Serial.print("TEMP:");
    Serial.println(currentTemp, 2);
    lastTempStatus = currentTemp;
  }

  if (firstSend || (fanWebAllowed ? 1 : 0) != lastFanAllowedStatus) {
    Serial.print("FAN_ALLOWED:");
    Serial.println(fanWebAllowed ? 1 : 0);
    lastFanAllowedStatus = fanWebAllowed ? 1 : 0;
  }

  if (firstSend || (fanActualState ? 1 : 0) != lastFanState) {
    Serial.print("FAN_STATE:");
    Serial.println(fanActualState ? 1 : 0);
    lastFanState = fanActualState ? 1 : 0;
  }

  if (firstSend || abs(lightValue - lastLight) > 50) {
    Serial.print("PHOTODIODE:");
    Serial.println(lightValue);
    lastLight = lightValue;
  }

  if (firstSend || (insideLightState ? 1 : 0) != lastWebLight) {
    Serial.print("WEB_LIGHT:");
    Serial.println(insideLightState ? 1 : 0);
    lastWebLight = insideLightState ? 1 : 0;
  }

  if (firstSend || (outsideAutoLightState ? 1 : 0) != lastPirLight) {
    Serial.print("PIR_LIGHT:");
    Serial.println(outsideAutoLightState ? 1 : 0);
    lastPirLight = outsideAutoLightState ? 1 : 0;
  }
  
  firstSend = false;
}

// ===== SETUP =====
void setup() {
  Serial.begin(115200);

  pinMode(PIR_OUTSIDE, INPUT_PULLDOWN);
  pinMode(PIR_INSIDE, INPUT_PULLDOWN);
  pinMode(LIGHT_SENSOR, INPUT);

  pinMode(OUTSIDE_LIGHT, OUTPUT);
  pinMode(INSIDE_LIGHT, OUTPUT);
  pinMode(RELAY_FAN, OUTPUT);

  digitalWrite(OUTSIDE_LIGHT, LOW);
  digitalWrite(INSIDE_LIGHT, LOW);
  digitalWrite(RELAY_FAN, HIGH);   // ACTIVE LOW: HIGH = tắt

  dht.begin();

  delay(20000); // PIR ổn định

  lastOutsideMotion = millis() - OFF_DELAY;
  lastInsideMotion  = millis() - OFF_DELAY;

  doorServo.attach(SERVO_PIN);
  doorServo.write(0);

  Serial.println("System Ready...");
}

// ===== LOOP =====
void loop() {
  uint8_t sensorState = 0;

  sensorState |= readPirOutside();
  sensorState |= readPirInside();
  sensorState |= readLight();
  sensorState |= readTemperature();

  unsigned long now = millis();

  // cập nhật thời gian chuyển động
  if (sensorState & PIR_OUTSIDE_BIT) {
    lastOutsideMotion = now;
  }

  if (sensorState & PIR_INSIDE_BIT) {
    lastInsideMotion = now;
  }


  // ===== QUẠT =====
  // temp < 30  -> web được quyền bật/tắt
  // temp >= 30 -> giữ logic tự động cũ
  bool fanActualState = false;

  if (fanWebAllowed) {
    if (webFanState) {
      digitalWrite(RELAY_FAN, LOW);   // ACTIVE LOW => bật
      fanActualState = true;
    } else {
      digitalWrite(RELAY_FAN, HIGH);  // tắt
      fanActualState = false;
    }
  } else {
    // giữ nguyên logic tự động cũ của bạn
    if ((sensorState & HOT_BIT) && (now - lastInsideMotion <= OFF_DELAY)) {
      digitalWrite(RELAY_FAN, LOW);
      fanActualState = true;
    } else {
      digitalWrite(RELAY_FAN, HIGH);
      fanActualState = false;
    }
  }

  // ===== ĐÈN TRONG NHÀ (WEB PYTHON) =====
  if (insideLightState) {
    digitalWrite(INSIDE_LIGHT, HIGH);
  } else {
    digitalWrite(INSIDE_LIGHT, LOW);
  }

  // ===== NHẬN LỆNH TỪ PYTHON =====
  if (Serial.available()) {
    String cmd = Serial.readStringUntil('\n');
    cmd.trim();

    static String lastCmdPrinted = "";
    if (cmd != lastCmdPrinted) {
      Serial.print("Nhan lenh tu Python: ");
      Serial.println(cmd);
      lastCmdPrinted = cmd;
    }

    // cửa
    if (cmd == "OPEN") {
      doorServo.write(135);
      Serial.println("Door OPEN");
    }
    else if (cmd == "CLOSE") {
      doorServo.write(0);
      Serial.println("Door CLOSE");
    }

    // đèn trong nhà
    else if (cmd == "LIGHT_ON") {
      insideLightState = true;
      Serial.println("Inside Light ON");
    }
    else if (cmd == "LIGHT_OFF") {
      insideLightState = false;
      Serial.println("Inside Light OFF");
    }
    
    // đèn ngoài từ Firebase/Python
    else if (cmd == "OUTSIDE_LIGHT_ON") {
      outsideAutoLightState = true;
      digitalWrite(OUTSIDE_LIGHT, HIGH);
      Serial.println("Outside Light ON");
    }
    else if (cmd == "OUTSIDE_LIGHT_OFF") {
      outsideAutoLightState = false;
      digitalWrite(OUTSIDE_LIGHT, LOW);
      Serial.println("Outside Light OFF");
    }

    // quạt từ web
    else if (cmd == "FAN_ON") {
      if (fanWebAllowed) {
        webFanState = true;
        Serial.println("Fan ON by WEB");
      } else {
        Serial.println("Fan ignored: AUTO mode");
      }
    }
    else if (cmd == "FAN_OFF") {
      if (fanWebAllowed) {
        webFanState = false;
        Serial.println("Fan OFF by WEB");
      } else {
        Serial.println("Fan ignored: AUTO mode");
      }
    }
  }

  // ===== GỬI DỮ LIỆU CHO PYTHON =====
  if (now - lastStatusSend >= 1000) {
    sendStatusToPython(fanActualState);
    lastStatusSend = now;
  }

  delay(200);
}