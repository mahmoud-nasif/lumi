// Firmware update over the UART from the XIAO (protocol and frame format: firmware/common/lumi_ota/lumi_ota_proto.h).
// The XIAO sends "OTA BEGIN <size> <md5>", then frames; this board writes them into the other app slot and restarts into it
// when the MD5 matches. Any failure or 5 s of silence drops the update and the running firmware carries on.
#pragma once
#include <Arduino.h>

// Handles one "OTA ..." line (case already upper, trimmed). Writes the "OK" / "ERR" reply itself.
void otaUartLine(const String &line);

// true from a successful "OTA BEGIN" until the update ends: the face is frozen, touch, IMU and events are off
bool otaUartActive();

// While active(): give it every byte that arrives on Serial1, and call tick() on each pass of the UART loop.
void otaUartFeed(uint8_t b);
void otaUartTick();
