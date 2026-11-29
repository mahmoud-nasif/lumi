// Firmware update over Wi-Fi (ArduinoOTA, UDP 3232, hostname lumi-head), so the board can be updated with no USB cable.
// Only started when the build defines a non-empty OTA_PASSWORD (platformio.ini passes it from the environment variable
// LUMI_OTA_PASSWORD; it is never written in a file). The flash has two app slots (default_8MB.csv: app0 and app1), so a
// failed or interrupted update leaves the running firmware in place.
#pragma once

void otaReport();      // call from setup(): prints one line saying whether OTA is on
void otaBegin();       // call once Wi-Fi is up (does nothing without a password)
void otaHandle();      // call from loop(); an update runs inside this call (loop() is blocked meanwhile)
bool otaEnabled();

// For the face board update (src/faceota.cpp): same quiet-down as an update of the XIAO itself, and the shared password
void otaPauseServices(bool pause);
const char *otaPassword();
