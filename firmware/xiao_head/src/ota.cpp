#include "ota.h"

#include <Arduino.h>
#include <ArduinoOTA.h>
#include <ESPmDNS.h>

#include "link.h"
#include "web.h"

#ifndef OTA_PASSWORD
#define OTA_PASSWORD ""  // no password, no OTA: an open update port would let anyone on the network flash the board
#endif

static const char *OTA_HOSTNAME = "lumi-head";
static const uint16_t OTA_PORT = 3232;
static bool s_enabled = false;

// Free the CPU, the Wi-Fi bandwidth and the sockets for the update: camera stream off, mic and speaker tasks idle
// (amp muted, I2S stopped), Wi-Fi link clients closed. ArduinoOTA opens its own connection right after this returns.
static void pauseForUpdate(bool pause) {
  webPauseStream(pause);
  linkPause(pause);
  if (pause) delay(150);  // the tasks look at the flag at least every 50 ms
}

void otaPauseServices(bool pause) { pauseForUpdate(pause); }
const char *otaPassword() { return OTA_PASSWORD; }

void otaReport() {
  if (strlen(OTA_PASSWORD) == 0) {
    Serial.println("OTA: off (build with LUMI_OTA_PASSWORD set to turn it on)");
  } else {
    Serial.printf("OTA: on, password set; listens on %s.local port %u once Wi-Fi is up\n", OTA_HOSTNAME, (unsigned)OTA_PORT);
  }
}

void otaBegin() {
  static bool started = false;
  if (started || strlen(OTA_PASSWORD) == 0) return;
  started = true;
  ArduinoOTA.setHostname(OTA_HOSTNAME);
  ArduinoOTA.setPort(OTA_PORT);
  ArduinoOTA.setPassword(OTA_PASSWORD);
  ArduinoOTA.setMdnsEnabled(false);  // main.cpp already runs mDNS as lumi-head; the service is added below
  ArduinoOTA.onStart([]() {
    Serial.println("OTA: update started, stream and audio stopped");
    pauseForUpdate(true);
  });
  ArduinoOTA.onEnd([]() { Serial.println("OTA: update done, restarting"); });
  ArduinoOTA.onError([](ota_error_t err) {
    Serial.printf("OTA: update failed (error %d), carrying on with the running firmware\n", (int)err);
    pauseForUpdate(false);
  });
  ArduinoOTA.begin();
  MDNS.enableArduino(OTA_PORT, true);  // lets the Arduino IDE list lumi-head as a network port
  s_enabled = true;
}

void otaHandle() {
  if (!s_enabled) return;
  ArduinoOTA.handle();
  // A whole update runs inside one handle() call and restarts the board when it succeeds. Still here and paused means it
  // failed, also on the few paths where ArduinoOTA gives up without calling onError.
  if (linkPaused()) pauseForUpdate(false);
}

bool otaEnabled() { return s_enabled; }
