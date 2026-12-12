#include <WiFi.h>
#include "secrets.h"
#include "wifi_manager.h"

void wifiSetup() {
  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  Serial.print("Menghubungkan Wi-Fi");
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }

  Serial.println();
  Serial.println("Wi-Fi terhubung");
  Serial.print("IP ESP32: ");
  Serial.println(WiFi.localIP());
}

bool wifiIsConnected() {
  return WiFi.status() == WL_CONNECTED;
}

void wifiMaintain() {
  if (wifiIsConnected()) return;

  Serial.println("Wi-Fi terputus, mencoba menghubungkan kembali...");
  WiFi.disconnect();
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }

  Serial.println();
  Serial.print("Wi-Fi tersambung kembali. IP: ");
  Serial.println(WiFi.localIP());
}
