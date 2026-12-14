#include <WiFi.h>
#include "app_config.h"
#include "secrets.h"
#include "mqtt_manager.h"

static WiFiClient wifiClient;
static PubSubClient mqttClient(wifiClient);
static unsigned long lastReconnectAttempt = 0;

void mqttSetup() {
  mqttClient.setServer(MQTT_HOST, MQTT_PORT);
  mqttClient.setCallback(mqttCallback);
  mqttClient.setBufferSize(512);
}

bool mqttIsConnected() {
  return mqttClient.connected();
}

void mqttPublishStatus(const char* gateStatus) {
  if (!mqttClient.connected()) return;

  char payload[180];
  snprintf(
    payload,
    sizeof(payload),
    "{\"device\":\"%s\",\"esp32_status\":\"ONLINE\",\"gate_status\":\"%s\"}",
    APP_DEVICE_NAME,
    gateStatus
  );

  mqttClient.publish(MQTT_STATUS_TOPIC, payload, true);
}

static void reconnectMqtt() {
  if (millis() - lastReconnectAttempt < 2000) return;
  lastReconnectAttempt = millis();

  Serial.print("Menghubungkan MQTT...");
  bool connected;

  if (strlen(MQTT_USER) > 0) {
    connected = mqttClient.connect(
      APP_DEVICE_NAME,
      MQTT_USER,
      MQTT_PASSWORD
    );
  } else {
    connected = mqttClient.connect(APP_DEVICE_NAME);
  }

  if (connected) {
    Serial.println(" berhasil");
    mqttClient.subscribe(MQTT_COMMAND_TOPIC);
    mqttPublishStatus("WAITING");
  } else {
    Serial.print(" gagal, state=");
    Serial.println(mqttClient.state());
  }
}

void mqttLoop() {
  if (!mqttClient.connected()) {
    reconnectMqtt();
  } else {
    mqttClient.loop();
  }
}
