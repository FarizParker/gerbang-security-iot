#include <Arduino.h>
#include "app_config.h"
#include "wifi_manager.h"
#include "mqtt_manager.h"

void setIndicators(bool red, bool yellow, bool green, bool buzzer) {
  digitalWrite(LED_RED_PIN, red ? HIGH : LOW);
  digitalWrite(LED_YELLOW_PIN, yellow ? HIGH : LOW);
  digitalWrite(LED_GREEN_PIN, green ? HIGH : LOW);
  digitalWrite(BUZZER_PIN, buzzer ? HIGH : LOW);
}

void applyCommand(const String& command) {
  if (command == "ACCESS_GRANTED" || command == "GATE_OPEN") {
    // Gerbang berstatus terbuka: indikator hijau.
    setIndicators(false, false, true, false);
    mqttPublishStatus("OPEN");
    Serial.println("Status gerbang: OPEN");
  } else if (command == "GATE_CLOSE" || command == "CLOSE") {
    // Gerbang berstatus tertutup/siaga: indikator kuning.
    setIndicators(false, true, false, false);
    mqttPublishStatus("CLOSED");
    Serial.println("Status gerbang: CLOSED");
  } else if (command == "ACCESS_DENIED" || command == "ANOMALY") {
    // Wajah tidak dikenali/anomali: merah dan buzzer.
    setIndicators(true, false, false, true);
    mqttPublishStatus("ALERT");
    Serial.println("Peringatan keamanan: akses ditolak/anomali");
    delay(500);
    digitalWrite(BUZZER_PIN, LOW);
  } else {
    // Perintah lain mengembalikan indikator ke mode menunggu.
    setIndicators(false, true, false, false);
    mqttPublishStatus("WAITING");
    Serial.println("Status gerbang: WAITING");
  }
}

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

void setup() {
  Serial.begin(115200);

  pinMode(LED_RED_PIN, OUTPUT);
  pinMode(LED_YELLOW_PIN, OUTPUT);
  pinMode(LED_GREEN_PIN, OUTPUT);
  pinMode(BUZZER_PIN, OUTPUT);

  setIndicators(false, true, false, false);
  Serial.println();
  Serial.println("GERBANG SECURITY IOT");
  Serial.print("Mode perangkat: ");
  Serial.println(APP_DEVICE_NAME);

  wifiSetup();
  mqttSetup();
}

void loop() {
  wifiMaintain();
  mqttLoop();
}
