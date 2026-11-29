// HTTP API. Port 80: / (test page), /capture (JPEG), /status (JSON), /control?framesize=vga&quality=12&vflip=0&hmirror=0,
// /face?c=..., /tone?hz=&ms=&v=, /servo?deg=90&speed=60 or /servo?off=1.
// Port 81: /stream (MJPEG, one client at a time; a separate server so the stream does not block port 80).
#pragma once
#include <stddef.h>

#define STATUS_JSON_SIZE 1152  // the /status JSON is about 900 characters at most

bool webBegin();
size_t statusJson(char *out, size_t outSize);  // also used by the "status" serial command
void webPauseStream(bool pause);                // OTA update: end the MJPEG stream and refuse new ones until resumed
