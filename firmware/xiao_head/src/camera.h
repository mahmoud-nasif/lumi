// Camera on the XIAO ESP32-S3 Sense. The sensor is detected at start-up, so the same firmware runs with any fitted camera.
#pragma once
#include <stddef.h>
#include <stdint.h>

bool cameraBegin();                  // false if no sensor answered; see cameraError()
bool cameraReady();
int cameraError();                   // esp_err_t from the last init, 0 if fine
const char *cameraSensorName();      // "OV2640", "OV3660", "OV5640", or "none"
uint16_t cameraSensorPid();
const char *cameraFrameSizeName();   // "vga", "hd", ...
int cameraQuality();                 // JPEG quality, lower is better (4..63)
bool cameraSetFrameSize(const char *name);
bool cameraSetQuality(int quality);
bool cameraSetFlip(bool vflip, bool hmirror);

// Some frame buffers hold data after the JPEG's end marker (up to about 100 kB seen on the OV3660). Send only this many bytes.
size_t cameraJpegLength(const uint8_t *buf, size_t len);
uint32_t cameraTrimmedFrames();
uint64_t cameraTrimmedBytes();
