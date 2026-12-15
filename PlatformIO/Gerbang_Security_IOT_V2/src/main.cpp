
#include <Arduino.h>
#include "app_config.h"
#include "wifi_manager.h"
#include "mqtt_manager.h"

// =====================================
// PENGATURAN POLA BUZZER
// =====================================

unsigned long buzzerTimer = 0;

bool buzzerActive = false;
uint8_t patternStep = 0;
uint8_t patternLength = 0;

// Pola buka: 2 kali bunyi
const uint16_t openPattern[] = {
  100, 100,
  100
};

// Pola tutup: 1 kali bunyi
const uint16_t closePattern[] = {
  150
};

// Pola anomali: 3 kali cepat + 1 kali panjang
const uint16_t anomalyPattern[] = {
  80, 70,
  80, 70,
  80, 70,
  800
};

const uint16_t* currentPattern = nullptr;

// =====================================
// MENGATUR LED
// =====================================

void setIndicators(bool red, bool yellow, bool green) {
  digitalWrite(LED_RED_PIN, red ? HIGH : LOW);
  digitalWrite(LED_YELLOW_PIN, yellow ? HIGH : LOW);
  digitalWrite(LED_GREEN_PIN, green ? HIGH : LOW);
}

// =====================================
// MENGHENTIKAN BUZZER
// =====================================

void stopBuzzer() {
  buzzerActive = false;
  patternStep = 0;
  patternLength = 0;
  currentPattern = nullptr;

  digitalWrite(BUZZER_PIN, LOW);
}

// =====================================
// MEMULAI POLA BUZZER
// =====================================

void startBuzzerPattern(const uint16_t* pattern, uint8_t length) {
  stopBuzzer();

  if (length == 0) return;

  currentPattern = pattern;
  patternLength = length;
  patternStep = 0;

  buzzerActive = true;
  digitalWrite(BUZZER_PIN, HIGH);

  buzzerTimer = millis();
}

// =====================================
// UPDATE BUZZER TANPA DELAY
// =====================================

void updateBuzzer() {
  if (!buzzerActive) return;

  if (millis() - buzzerTimer < currentPattern[patternStep]) {
    return;
  }

  buzzerTimer = millis();
  patternStep++;

  if (patternStep >= patternLength) {
    stopBuzzer();
    return;
  }

  // Langkah genap = ON
  // Langkah ganjil = OFF
  if (patternStep % 2 == 0) {
    digitalWrite(BUZZER_PIN, HIGH);
  } else {
    digitalWrite(BUZZER_PIN, LOW);
  }
}

// =====================================
// MEMPROSES PERINTAH MQTT
// =====================================

void applyCommand(const String& command) {

  stopBuzzer();

  if (command == "ACCESS_GRANTED" || command == "GATE_OPEN") {

    setIndicators(false, false, true);

    startBuzzerPattern(
      openPattern,
      sizeof(openPattern) / sizeof(openPattern[0])
    );

    mqttPublishStatus("OPEN");

    Serial.println("GERBANG OPEN - Buzzer 2 kali");

  } else if (command == "GATE_CLOSE" || command == "CLOSE") {

    setIndicators(false, true, false);

    startBuzzerPattern(
      closePattern,
      sizeof(closePattern) / sizeof(closePattern[0])
    );

    mqttPublishStatus("CLOSED");

    Serial.println("GERBANG CLOSED - Buzzer 1 kali");

  } else if (command == "ACCESS_DENIED" || command == "ANOMALY") {

    setIndicators(true, false, false);

    startBuzzerPattern(
      anomalyPattern,
      sizeof(anomalyPattern) / sizeof(anomalyPattern[0])
    );

    mqttPublishStatus("ALERT");

    Serial.println("ANOMALI - 3 bunyi cepat + 1 bunyi panjang");

  } else {

    setIndicators(false, true, false);

    mqttPublishStatus("WAITING");

    Serial.println("STATUS GERBANG: WAITING");
  }
}

// =====================================
// CALLBACK MQTT
// =====================================

void mqttCallback(char* topic, byte* payload, unsigned int length) {

  String command;
  command.reserve(length);

  for (unsigned int i = 0; i < length; i++) {
    command += static_cast<char>(payload[i]);
  }

  Serial.print("MQTT [");
  Serial.print(topic);
  Serial.print("] ");

  Serial.println(command);

  applyCommand(command);
}

// =====================================
// SETUP ESP32
// =====================================

void setup() {

  Serial.begin(115200);

  pinMode(LED_RED_PIN, OUTPUT);
  pinMode(LED_YELLOW_PIN, OUTPUT);
  pinMode(LED_GREEN_PIN, OUTPUT);
  pinMode(BUZZER_PIN, OUTPUT);

  stopBuzzer();

  setIndicators(false, true, false);

  Serial.println();
  Serial.println("GERBANG SECURITY IOT");

  Serial.print("Mode perangkat: ");
  Serial.println(APP_DEVICE_NAME);

  wifiSetup();
  mqttSetup();
}

// =====================================
// LOOP UTAMA
// =====================================

void loop() {

  wifiMaintain();

  mqttLoop();

  updateBuzzer();
}
