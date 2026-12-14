#pragma once

#include <Arduino.h>

// Mode dipilih melalui environment PlatformIO: node1 atau node2.
#ifndef APP_DEVICE_MODE
#define APP_DEVICE_MODE 1
#endif

#if APP_DEVICE_MODE == 1
  #define APP_DEVICE_NAME "gerbang-esp32-node1"
#elif APP_DEVICE_MODE == 2
  #define APP_DEVICE_NAME "gerbang-esp32-node2"
#else
  #error "APP_DEVICE_MODE harus bernilai 1 atau 2"
#endif

// Sesuaikan pin berikut dengan rangkaian ESP32.
constexpr uint8_t LED_RED_PIN    = 25;
constexpr uint8_t LED_YELLOW_PIN = 26;
constexpr uint8_t LED_GREEN_PIN  = 27;
constexpr uint8_t BUZZER_PIN     = 33;

// Topik MQTT yang dipakai paket Gerbang Security.
constexpr char MQTT_COMMAND_TOPIC[] = "gerbang/esp32/command";
constexpr char MQTT_STATUS_TOPIC[]  = "gerbang/esp32/status";
