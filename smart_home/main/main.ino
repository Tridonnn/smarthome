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
#define LIGHT_THRESHOLD 2000
#define TEMP_THRESHOLD 30

// Thời gian tắt khi không có người
#define OFF_DELAY 120000

// ===== BIT MASK =====
#define PIR_OUTSIDE_BIT 0x01
#define PIR_INSIDE_BIT  0x02
#define DARK_BIT        0x04
#define HOT_BIT         0x08

unsigned long lastOutsideMotion;
unsigned long lastInsideMotion;

// trạng thái đèn trong nhà (web)
bool insideLightState = false;

// ===== PIR NGOÀI =====
uint8_t readPirOutside() {
  if (digitalRead(PIR_OUTSIDE) == HIGH)
    return PIR_OUTSIDE_BIT;
  return 0;
}

// ===== PIR TRONG =====
uint8_t readPirInside() {
  if (digitalRead(PIR_INSIDE) == HIGH)
    return PIR_INSIDE_BIT;
  return 0;
}

// ===== ÁNH SÁNG =====
uint8_t readLight() {

  int lightValue = analogRead(LIGHT_SENSOR);

  Serial.print("Light: ");
  Serial.println(lightValue);

  if (lightValue < LIGHT_THRESHOLD)
    return DARK_BIT;

  return 0;
}

// ===== NHIỆT ĐỘ =====
uint8_t readTemperature() {

  float temp = dht.readTemperature();

  if (isnan(temp))
    return 0;

  Serial.print("Temp: ");
  Serial.println(temp);

  if (temp >= TEMP_THRESHOLD)
    return HOT_BIT;

  return 0;
}

// ===== SETUP =====
void setup() {

  Serial.begin(115200);

  pinMode(PIR_OUTSIDE, INPUT);
  pinMode(PIR_INSIDE, INPUT);
  pinMode(LIGHT_SENSOR, INPUT);

  pinMode(OUTSIDE_LIGHT, OUTPUT);
  pinMode(INSIDE_LIGHT, OUTPUT);
  pinMode(RELAY_FAN, OUTPUT);

  digitalWrite(OUTSIDE_LIGHT, LOW);
  digitalWrite(INSIDE_LIGHT, LOW);
  digitalWrite(RELAY_FAN, HIGH);

  dht.begin();

  delay(5000); // PIR ổn định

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

  // ===== ĐÈN NGOÀI (AUTO) =====
  if ((sensorState & DARK_BIT) && (now - lastOutsideMotion <= OFF_DELAY)) {
    digitalWrite(OUTSIDE_LIGHT, LOW);
  }
  else {
    digitalWrite(OUTSIDE_LIGHT, HIGH);
  }

  // ===== QUẠT =====
  if ((sensorState & HOT_BIT) && (now - lastInsideMotion <= OFF_DELAY)) {
    digitalWrite(RELAY_FAN, LOW);
  }
  else {
    digitalWrite(RELAY_FAN, HIGH);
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

  // cửa
  if (cmd == "OPEN") {
    doorServo.write(90);
    Serial.println("Door OPEN");
  }

  if (cmd == "CLOSE") {
    doorServo.write(0);
    Serial.println("Door CLOSE");
  }

  // đèn trong nhà
  if (cmd == "LIGHT_ON") {
    insideLightState = true;
    Serial.println("Inside Light ON");
  }

  if (cmd == "LIGHT_OFF") {
    insideLightState = false;
    Serial.println("Inside Light OFF");
  }

  }

  delay(200);
}