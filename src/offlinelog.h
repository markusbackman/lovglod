#pragma once

#include <ArduinoJson.h>
#include <WiFi.h>
#include <esp_system.h>

namespace OfflineLog {

enum class Stage : uint8_t { NoAp, Auth, NoIp, Dns, Server, Count };

void begin(uint32_t boot, esp_reset_reason_t reset, bool nightly);
void wifiEvent(WiFiEvent_t event, WiFiEventInfo_t info);
void beginConnect(const String &ssid, bool portalRetry);
void connectTimedOut();
void noteOnline();
void noteSetup();
void notePortalOpened();
void noteWifiChanged();
void noteScannedAp(const uint8_t *bssid, int32_t channel, int32_t rssi);
void noteFailure(Stage stage, int16_t reason = 0);
void noteFirstReport();
uint32_t recoverySequence();
void loop(bool inLiveWindow);

bool hasData();
void toJson(JsonObject out);
String summary();
void clear();

}  // namespace OfflineLog
