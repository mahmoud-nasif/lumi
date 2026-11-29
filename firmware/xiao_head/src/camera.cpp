#include "camera.h"

#include <Arduino.h>
#include <string.h>

#include "esp_camera.h"

// Pins of the Sense camera connector, same as CAMERA_MODEL_XIAO_ESP32S3 in the Arduino core's camera_pins.h.
static const int PIN_XCLK = 10, PIN_SIOD = 40, PIN_SIOC = 39, PIN_VSYNC = 38, PIN_HREF = 47, PIN_PCLK = 13;
static const int PIN_D0 = 15, PIN_D1 = 17, PIN_D2 = 18, PIN_D3 = 16, PIN_D4 = 14, PIN_D5 = 12, PIN_D6 = 11, PIN_D7 = 48;

struct FrameSizeName {
  const char *name;
  framesize_t size;
};
static const FrameSizeName FRAME_SIZES[] = {
    {"qvga", FRAMESIZE_QVGA},  // 320x240
    {"vga", FRAMESIZE_VGA},    // 640x480
    {"svga", FRAMESIZE_SVGA},  // 800x600
    {"xga", FRAMESIZE_XGA},    // 1024x768
    {"hd", FRAMESIZE_HD},      // 1280x720
    {"sxga", FRAMESIZE_SXGA},  // 1280x1024
    {"uxga", FRAMESIZE_UXGA},  // 1600x1200
};

static bool s_ready = false;
static int s_error = 0;
static const char *s_frameSizeName = "none";
static int s_quality = 12;

bool cameraBegin() {
  camera_config_t c = {};
  c.pin_pwdn = -1;
  c.pin_reset = -1;
  c.pin_xclk = PIN_XCLK;
  c.pin_sccb_sda = PIN_SIOD;
  c.pin_sccb_scl = PIN_SIOC;
  c.pin_d0 = PIN_D0;
  c.pin_d1 = PIN_D1;
  c.pin_d2 = PIN_D2;
  c.pin_d3 = PIN_D3;
  c.pin_d4 = PIN_D4;
  c.pin_d5 = PIN_D5;
  c.pin_d6 = PIN_D6;
  c.pin_d7 = PIN_D7;
  c.pin_vsync = PIN_VSYNC;
  c.pin_href = PIN_HREF;
  c.pin_pclk = PIN_PCLK;
  c.xclk_freq_hz = 20000000;
  c.ledc_timer = LEDC_TIMER_0;
  c.ledc_channel = LEDC_CHANNEL_0;
  c.pixel_format = PIXFORMAT_JPEG;
  // The JPEG buffers are sized from the frame size given here, so start large (all three sensors reach UXGA) and step down below.
  c.frame_size = FRAMESIZE_UXGA;
  c.jpeg_quality = s_quality;
  c.fb_count = 2;
  c.fb_location = CAMERA_FB_IN_PSRAM;
  c.grab_mode = CAMERA_GRAB_LATEST;

  s_error = esp_camera_init(&c);
  if (s_error != ESP_OK) return false;
  s_ready = true;
  cameraSetFrameSize("vga");
  return true;
}

bool cameraReady() { return s_ready; }
int cameraError() { return s_error; }

const char *cameraSensorName() {
  if (!s_ready) return "none";
  sensor_t *s = esp_camera_sensor_get();
  if (!s) return "none";
  camera_sensor_info_t *info = esp_camera_sensor_get_info(&s->id);
  return info ? info->name : "unknown";
}

uint16_t cameraSensorPid() {
  if (!s_ready) return 0;
  sensor_t *s = esp_camera_sensor_get();
  return s ? s->id.PID : 0;
}

const char *cameraFrameSizeName() { return s_frameSizeName; }
int cameraQuality() { return s_quality; }

bool cameraSetFrameSize(const char *name) {
  if (!s_ready) return false;
  sensor_t *s = esp_camera_sensor_get();
  if (!s) return false;
  for (const FrameSizeName &f : FRAME_SIZES) {
    if (strcmp(f.name, name) == 0) {
      if (s->set_framesize(s, f.size) != 0) return false;
      s_frameSizeName = f.name;
      return true;
    }
  }
  return false;
}

bool cameraSetQuality(int quality) {
  if (!s_ready || quality < 4 || quality > 63) return false;
  sensor_t *s = esp_camera_sensor_get();
  if (!s || s->set_quality(s, quality) != 0) return false;
  s_quality = quality;
  return true;
}

static volatile uint32_t s_trimmedFrames = 0;
static volatile uint64_t s_trimmedBytes = 0;

size_t cameraJpegLength(const uint8_t *buf, size_t len) {
  // 0xFF is byte-stuffed inside JPEG data, so the first FF D9 is the end of the image.
  const uint8_t *p = buf;
  const uint8_t *end = buf + len;
  while (p < end) {
    p = (const uint8_t *)memchr(p, 0xFF, end - p);
    if (!p || p + 1 >= end) break;
    if (p[1] == 0xD9) {
      size_t jpegLen = (p + 2) - buf;
      if (jpegLen < len) {
        s_trimmedFrames = s_trimmedFrames + 1;
        s_trimmedBytes = s_trimmedBytes + (len - jpegLen);
      }
      return jpegLen;
    }
    p++;
  }
  return len;  // no end marker: leave the frame alone
}

uint32_t cameraTrimmedFrames() { return s_trimmedFrames; }
uint64_t cameraTrimmedBytes() { return s_trimmedBytes; }

bool cameraSetFlip(bool vflip, bool hmirror) {
  if (!s_ready) return false;
  sensor_t *s = esp_camera_sensor_get();
  if (!s) return false;
  return s->set_vflip(s, vflip ? 1 : 0) == 0 && s->set_hmirror(s, hmirror ? 1 : 0) == 0;
}
