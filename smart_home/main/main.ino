#include <Wire.h>
#include <BH1750.h>
#include <DHT.h>

#define DHTPIN 5
#define DHTTYPE DHT22

// PIR
#define PIR_OUTSIDE 27
#define PIR_INSIDE 26

// Relay (ACTIVE LOW)
#define RELAY_OUTSIDE_LIGHT 23
#define RELAY_FAN 19

// Ngưỡng
#define LIGHT_THRESHOLD 80
#define TEMP_THRESHOLD 30

// Thời gian giữ (ms)
#define LIGHT_DELAY 20000

BH1750 lightMeter;
DHT dht(DHTPIN, DHTTYPE);

unsigned long outsideTimer = 0;
unsigned long insideTimer = 0;

void setup() {
  Serial.begin(115200);

  pinMode(PIR_OUTSIDE, INPUT);
  pinMode(PIR_INSIDE, INPUT);

  pinMode(RELAY_OUTSIDE_LIGHT, OUTPUT);
  pinMode(RELAY_FAN, OUTPUT);

  digitalWrite(RELAY_OUTSIDE_LIGHT, HIGH);
  digitalWrite(RELAY_FAN, HIGH);

  Wire.begin(21, 22);
  lightMeter.begin();
  dht.begin();

  delay(40000);   // chờ PIR ổn định

  Serial.println("System Ready...");
}

void loop() {

  float lux = lightMeter.readLightLevel();
  float temperature = dht.readTemperature();

  int motionOutside = digitalRead(PIR_OUTSIDE);
  int motionInside = digitalRead(PIR_INSIDE);

  unsigned long now = millis();

  Serial.print("Lux: ");
  Serial.print(lux);
  Serial.print(" | Temp: ");
  Serial.print(temperature);
  Serial.print(" | PIR Out: ");
  Serial.print(motionOutside);
  Serial.print(" | PIR In: ");
  Serial.println(motionInside);

  // ===== NGOÀI NHÀ =====
  if (lux < LIGHT_THRESHOLD && motionOutside == HIGH) {
    outsideTimer = now;
  }

  if (now - outsideTimer <= LIGHT_DELAY) {
    digitalWrite(RELAY_OUTSIDE_LIGHT, LOW);   // bật đèn ngoài
  } else {
    digitalWrite(RELAY_OUTSIDE_LIGHT, HIGH);  // tắt đèn ngoài
  }

  // ===== TRONG NHÀ (CHỈ QUẠT) =====
  if (motionInside == HIGH) {
    insideTimer = now;
  }

  if (now - insideTimer <= LIGHT_DELAY && temperature >= TEMP_THRESHOLD) {
    digitalWrite(RELAY_FAN, LOW);   // bật quạt
  } else {
    digitalWrite(RELAY_FAN, HIGH);  // tắt quạt
  }

  delay(100);
}