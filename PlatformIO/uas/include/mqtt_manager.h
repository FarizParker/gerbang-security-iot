#pragma once

#include <Arduino.h>
#include <PubSubClient.h>

void mqttSetup();
void mqttLoop();
bool mqttIsConnected();
void mqttPublishStatus(const char* gateStatus);

// Callback didefinisikan di src/main.cpp.
void mqttCallback(char* topic, byte* payload, unsigned int length);
