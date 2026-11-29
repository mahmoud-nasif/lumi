#include "web.h"

#include <Arduino.h>
#include <WiFi.h>
#include <stdlib.h>
#include <string.h>

#include "camera.h"
#include "esp_camera.h"
#include "esp_http_server.h"
#include "audio.h"
#include "link.h"
#include "mic.h"
#include "ota.h"
#include "servo.h"
#include "faceota.h"
#include "uartlink.h"

#define BOUNDARY "lumiframe"

static httpd_handle_t s_apiServer = nullptr;
static httpd_handle_t s_streamServer = nullptr;

// Stream statistics, written by the stream task and read by /status.
static volatile bool s_streaming = false;
static volatile uint32_t s_streamFrames = 0;     // total frames sent since boot
static volatile uint64_t s_streamBytes = 0;      // total bytes sent since boot
static volatile uint32_t s_streamCount = 0;      // stream connections since boot
static volatile uint32_t s_captureFails = 0;     // esp_camera_fb_get returned nothing
static volatile float s_fps = 0;                 // over the last second of streaming
static volatile float s_kbps = 0;                // over the last second of streaming
static volatile uint32_t s_lastFrameBytes = 0;
static volatile bool s_streamPaused = false;     // OTA update: the stream ends and no new one starts

static const char *resetReasonName() {
  switch (esp_reset_reason()) {
    case ESP_RST_POWERON: return "power_on";
    case ESP_RST_SW: return "software";
    case ESP_RST_PANIC: return "panic";
    case ESP_RST_INT_WDT: return "int_watchdog";
    case ESP_RST_TASK_WDT: return "task_watchdog";
    case ESP_RST_WDT: return "watchdog";
    case ESP_RST_BROWNOUT: return "brownout";
    case ESP_RST_USB: return "usb";
    case ESP_RST_EXT: return "external";
    case ESP_RST_DEEPSLEEP: return "deepsleep";
    default: return "unknown";
  }
}

size_t statusJson(char *out, size_t outSize) {
  bool wifi = WiFi.status() == WL_CONNECTED;
  int n = snprintf(out, outSize,
                   "{\"sensor\":\"%s\",\"pid\":\"0x%04x\",\"camera_ok\":%s,\"camera_err\":%d,"
                   "\"framesize\":\"%s\",\"quality\":%d,"
                   "\"streaming\":%s,\"fps\":%.1f,\"kbps\":%.0f,\"last_frame_bytes\":%u,"
                   "\"stream_frames\":%u,\"stream_bytes\":%llu,\"stream_connections\":%u,\"capture_fails\":%u,"
                   "\"frames_trimmed\":%u,\"bytes_trimmed\":%llu,"
                   "\"uptime_s\":%lu,\"reset_reason\":\"%s\",\"chip_temp_c\":%.1f,"
                   "\"heap_free\":%u,\"heap_min\":%u,\"psram_free\":%u,"
                   "\"wifi\":%s,\"ip\":\"%s\",\"rssi\":%d,"
                   "\"link_control\":%s,\"link_mic\":%s,\"link_spk\":%s,\"link_events_dropped\":%u,"
                   "\"spk_playing\":%s,\"spk_buffered_ms\":%u,\"spk_underruns\":%u,\"spk_volume\":%d,\"amp_on\":%s,"
                   "\"mic_chunks_sent\":%u,\"mic_chunks_dropped\":%u,\"ota\":%s}",
                   cameraSensorName(), (unsigned)cameraSensorPid(), cameraReady() ? "true" : "false", cameraError(),
                   cameraFrameSizeName(), cameraQuality(),
                   s_streaming ? "true" : "false", (double)s_fps, (double)s_kbps, (unsigned)s_lastFrameBytes,
                   (unsigned)s_streamFrames, (unsigned long long)s_streamBytes, (unsigned)s_streamCount, (unsigned)s_captureFails,
                   (unsigned)cameraTrimmedFrames(), (unsigned long long)cameraTrimmedBytes(),
                   (unsigned long)(millis() / 1000), resetReasonName(), (double)temperatureRead(),
                   (unsigned)ESP.getFreeHeap(), (unsigned)ESP.getMinFreeHeap(), (unsigned)ESP.getFreePsram(),
                   wifi ? "true" : "false", wifi ? WiFi.localIP().toString().c_str() : "", wifi ? (int)WiFi.RSSI() : 0,
                   linkControlConnected() ? "true" : "false", micStreamConnected() ? "true" : "false",
                   audioSpeakerConnected() ? "true" : "false", (unsigned)linkEventsDropped(),
                   audioPlaying() ? "true" : "false", (unsigned)audioBufferedMs(), (unsigned)audioUnderruns(), audioVolume(),
                   audioAmpOn() ? "true" : "false", (unsigned)micChunksSent(), (unsigned)micChunksDropped(), otaEnabled() ? "true" : "false");
  return n < 0 ? 0 : (size_t)n;
}

static esp_err_t handleStatus(httpd_req_t *req) {
  char json[STATUS_JSON_SIZE];
  size_t len = statusJson(json, sizeof(json));
  httpd_resp_set_type(req, "application/json");
  httpd_resp_set_hdr(req, "Access-Control-Allow-Origin", "*");
  return httpd_resp_send(req, json, len);
}

static esp_err_t handleCapture(httpd_req_t *req) {
  camera_fb_t *fb = esp_camera_fb_get();
  if (!fb) {
    s_captureFails = s_captureFails + 1;
    httpd_resp_send_500(req);
    return ESP_FAIL;
  }
  httpd_resp_set_type(req, "image/jpeg");
  httpd_resp_set_hdr(req, "Access-Control-Allow-Origin", "*");
  esp_err_t r = httpd_resp_send(req, (const char *)fb->buf, cameraJpegLength(fb->buf, fb->len));
  esp_camera_fb_return(fb);
  return r;
}

static esp_err_t handleControl(httpd_req_t *req) {
  char query[96];
  char value[16];
  bool ok = true;
  if (httpd_req_get_url_query_str(req, query, sizeof(query)) != ESP_OK) {
    httpd_resp_send_err(req, HTTPD_400_BAD_REQUEST, "no query");
    return ESP_FAIL;
  }
  if (httpd_query_key_value(query, "framesize", value, sizeof(value)) == ESP_OK) ok = cameraSetFrameSize(value) && ok;
  if (httpd_query_key_value(query, "quality", value, sizeof(value)) == ESP_OK) ok = cameraSetQuality(atoi(value)) && ok;
  bool vflip = false, hmirror = false, flip = false;
  if (httpd_query_key_value(query, "vflip", value, sizeof(value)) == ESP_OK) { vflip = atoi(value) != 0; flip = true; }
  if (httpd_query_key_value(query, "hmirror", value, sizeof(value)) == ESP_OK) { hmirror = atoi(value) != 0; flip = true; }
  if (flip) ok = cameraSetFlip(vflip, hmirror) && ok;
  if (!ok) {
    httpd_resp_send_err(req, HTTPD_400_BAD_REQUEST, "bad value");
    return ESP_FAIL;
  }
  return handleStatus(req);
}

// A small test page: live stream, frame size and quality selectors, live numbers.
static const char PAGE[] = R"HTML(<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Lumi camera</title><style>
body{font:14px system-ui;margin:16px;background:#16181c;color:#e8e8e8}
img{max-width:100%;background:#000;display:block;margin-bottom:12px}
select{font:inherit;margin-right:12px}pre{white-space:pre-wrap;color:#a9b1bd}
</style></head><body>
<img id="v" alt="stream">
<label>Size <select id="fs"><option>qvga<option selected>vga<option>svga<option>xga<option>hd<option>sxga<option>uxga</select></label>
<label>Quality <select id="q"><option>6<option>10<option selected>12<option>20<option>30</select></label>
<pre id="s"></pre>
<script>
const h=location.hostname;
document.getElementById('v').src='http://'+h+':81/stream';
const set=(k,v)=>fetch('/control?'+k+'='+v);
document.getElementById('fs').onchange=e=>set('framesize',e.target.value);
document.getElementById('q').onchange=e=>set('quality',e.target.value);
setInterval(async()=>{try{const r=await fetch('/status');document.getElementById('s').textContent=JSON.stringify(await r.json(),null,1)}catch(e){}},2000);
</script></body></html>)HTML";

static esp_err_t handleIndex(httpd_req_t *req) {
  httpd_resp_set_type(req, "text/html");
  return httpd_resp_send(req, PAGE, HTTPD_RESP_USE_STRLEN);
}

static esp_err_t handleStream(httpd_req_t *req) {
  static const char PART_END[] = "\r\n--" BOUNDARY "\r\n";
  char partHeader[80];
  if (s_streamPaused) {
    httpd_resp_set_status(req, "503 Service Unavailable");
    return httpd_resp_send(req, "updating", HTTPD_RESP_USE_STRLEN);
  }

  httpd_resp_set_type(req, "multipart/x-mixed-replace;boundary=" BOUNDARY);
  httpd_resp_set_hdr(req, "Access-Control-Allow-Origin", "*");
  esp_err_t r = httpd_resp_send_chunk(req, PART_END, strlen(PART_END));

  s_streaming = true;
  s_streamCount = s_streamCount + 1;
  uint32_t windowStart = millis(), windowFrames = 0, windowBytes = 0;

  while (r == ESP_OK && !s_streamPaused) {
    camera_fb_t *fb = esp_camera_fb_get();
    if (!fb) {
      s_captureFails = s_captureFails + 1;
      delay(10);
      continue;
    }
    size_t frameLen = cameraJpegLength(fb->buf, fb->len);
    int headerLen = snprintf(partHeader, sizeof(partHeader), "Content-Type: image/jpeg\r\nContent-Length: %u\r\n\r\n", (unsigned)frameLen);
    r = httpd_resp_send_chunk(req, partHeader, headerLen);
    if (r == ESP_OK) r = httpd_resp_send_chunk(req, (const char *)fb->buf, frameLen);
    if (r == ESP_OK) r = httpd_resp_send_chunk(req, PART_END, strlen(PART_END));
    esp_camera_fb_return(fb);
    if (r != ESP_OK) break;

    s_lastFrameBytes = frameLen;
    s_streamFrames = s_streamFrames + 1;
    s_streamBytes = s_streamBytes + frameLen;
    windowFrames++;
    windowBytes += frameLen;
    uint32_t elapsed = millis() - windowStart;
    if (elapsed >= 1000) {
      s_fps = windowFrames * 1000.0f / elapsed;
      s_kbps = windowBytes * 8.0f / elapsed;
      windowStart += elapsed;
      windowFrames = 0;
      windowBytes = 0;
    }
  }

  s_streaming = false;
  s_fps = 0;
  s_kbps = 0;
  return r;
}

// GET /face?c=E%20happy : send one command line to the face board (see firmware/face_board) and return its reply.
static void urlDecode(const char *in, char *out, size_t outSize) {
  size_t o = 0;
  for (size_t i = 0; in[i] && o + 1 < outSize; i++) {
    if (in[i] == '+') {
      out[o++] = ' ';
    } else if (in[i] == '%' && in[i + 1] && in[i + 2]) {
      char hex[3] = {in[i + 1], in[i + 2], 0};
      out[o++] = (char)strtol(hex, nullptr, 16);
      i += 2;
    } else {
      out[o++] = in[i];
    }
  }
  out[o] = 0;
}

static esp_err_t handleFace(httpd_req_t *req) {
  char query[160], raw[128], cmd[96];
  if (httpd_req_get_url_query_str(req, query, sizeof(query)) != ESP_OK || httpd_query_key_value(query, "c", raw, sizeof(raw)) != ESP_OK) {
    httpd_resp_send_err(req, HTTPD_400_BAD_REQUEST, "use /face?c=E%20happy");
    return ESP_FAIL;
  }
  urlDecode(raw, cmd, sizeof(cmd));
  String reply;
  bool ok = uartLinkSend(String(cmd), reply);
  reply.replace("\"", "'");
  char json[256];
  int n = snprintf(json, sizeof(json), "{\"sent\":\"%s\",\"ok\":%s,\"reply\":\"%s\"}", cmd, ok ? "true" : "false", reply.c_str());
  httpd_resp_set_type(req, "application/json");
  httpd_resp_set_hdr(req, "Access-Control-Allow-Origin", "*");
  return httpd_resp_send(req, json, n > 0 ? (ssize_t)n : 0);
}

// GET /tone?hz=440&ms=500&v=25 : play a test tone on the amp (docs/HARDWARE.md for the wiring). Blocks this request for up to 3 s.
static esp_err_t handleTone(httpd_req_t *req) {
  char query[96], val[12];
  long hz = 440, ms = 500, vol = 25;
  if (httpd_req_get_url_query_str(req, query, sizeof(query)) == ESP_OK) {
    if (httpd_query_key_value(query, "hz", val, sizeof(val)) == ESP_OK) hz = atol(val);
    if (httpd_query_key_value(query, "ms", val, sizeof(val)) == ESP_OK) ms = atol(val);
    if (httpd_query_key_value(query, "v", val, sizeof(val)) == ESP_OK) vol = atol(val);
  }
  bool ok = audioTone((uint16_t)hz, (uint16_t)ms, (uint8_t)vol);
  char json[96];
  int n = snprintf(json, sizeof(json), "{\"ok\":%s,\"hz\":%ld,\"ms\":%ld,\"v\":%ld}", ok ? "true" : "false", hz, ms, vol);
  httpd_resp_set_type(req, "application/json");
  httpd_resp_set_hdr(req, "Access-Control-Allow-Origin", "*");
  return httpd_resp_send(req, json, n > 0 ? (ssize_t)n : 0);
}

// GET /servo?deg=90[&speed=60] | /servo?off=1 | /servo : move or release the pan servo; always the servo state as JSON.
// deg must be 30..150 (the software limits); speed in deg/s is clamped to 5..360 like "servo speed" on USB.
static esp_err_t handleServo(httpd_req_t *req) {
  char query[96], val[16];
  bool ok = true;
  if (httpd_req_get_url_query_str(req, query, sizeof(query)) == ESP_OK) {
    if (httpd_query_key_value(query, "off", val, sizeof(val)) == ESP_OK && atoi(val) != 0) {
      servoOff();
    } else {
      if (httpd_query_key_value(query, "speed", val, sizeof(val)) == ESP_OK) {
        char *end = nullptr;
        float speed = strtof(val, &end);
        if (end != val && speed > 0) servoSetSpeed(speed);
        else ok = false;
      }
      if (httpd_query_key_value(query, "deg", val, sizeof(val)) == ESP_OK) {
        char *end = nullptr;
        float deg = strtof(val, &end);
        if (end != val && deg >= SERVO_LIMIT_MIN_DEG && deg <= SERVO_LIMIT_MAX_DEG) servoMove(deg);
        else ok = false;
      }
    }
  }
  bool active;
  float pos, target;
  servoSnapshot(&active, &pos, &target);
  char json[128];
  int n = snprintf(json, sizeof(json), "{\"ok\":%s,\"servo_active\":%s,\"servo_pos\":%.1f,\"servo_target\":%.1f}", ok ? "true" : "false",
                   active ? "true" : "false", (double)pos, (double)target);
  httpd_resp_set_type(req, "application/json");
  httpd_resp_set_hdr(req, "Access-Control-Allow-Origin", "*");
  return httpd_resp_send(req, json, n > 0 ? (ssize_t)n : 0);
}

void webPauseStream(bool pause) { s_streamPaused = pause; }

bool webBegin() {
  // lwIP has 16 sockets in all. Each server takes 2 for itself, OTA 1 (2 while updating), the Wi-Fi link 3 listening + 3
  // clients; the rest is shared by the HTTP clients. LRU purge closes the oldest idle browser connection when full.
  httpd_config_t api = HTTPD_DEFAULT_CONFIG();
  api.server_port = 80;
  api.ctrl_port = 32768;
  api.lru_purge_enable = true;
  api.max_open_sockets = 4;
  api.max_uri_handlers = 14;
  api.stack_size = 6144;  // /status keeps a 1.1 kB JSON buffer on this task's stack
  if (httpd_start(&s_apiServer, &api) != ESP_OK) return false;
  const httpd_uri_t routes[] = {
      {.uri = "/", .method = HTTP_GET, .handler = handleIndex, .user_ctx = nullptr},
      {.uri = "/status", .method = HTTP_GET, .handler = handleStatus, .user_ctx = nullptr},
      {.uri = "/capture", .method = HTTP_GET, .handler = handleCapture, .user_ctx = nullptr},
      {.uri = "/control", .method = HTTP_GET, .handler = handleControl, .user_ctx = nullptr},
      {.uri = "/face", .method = HTTP_GET, .handler = handleFace, .user_ctx = nullptr},
      {.uri = "/tone", .method = HTTP_GET, .handler = handleTone, .user_ctx = nullptr},
      {.uri = "/servo", .method = HTTP_GET, .handler = handleServo, .user_ctx = nullptr},
      {.uri = "/face_ota", .method = HTTP_GET, .handler = faceOtaGet, .user_ctx = nullptr},
      {.uri = "/face_ota", .method = HTTP_POST, .handler = faceOtaPost, .user_ctx = nullptr},
      {.uri = "/xiao_ota", .method = HTTP_POST, .handler = xiaoOtaPost, .user_ctx = nullptr},
  };
  for (const httpd_uri_t &route : routes) httpd_register_uri_handler(s_apiServer, &route);

  httpd_config_t stream = HTTPD_DEFAULT_CONFIG();
  stream.server_port = 81;
  stream.ctrl_port = 32769;
  stream.lru_purge_enable = true;
  stream.max_open_sockets = 1;  // one viewer at a time anyway: the handler holds the server task while it streams
  if (httpd_start(&s_streamServer, &stream) != ESP_OK) return false;
  const httpd_uri_t streamRoute = {.uri = "/stream", .method = HTTP_GET, .handler = handleStream, .user_ctx = nullptr};
  httpd_register_uri_handler(s_streamServer, &streamRoute);
  return true;
}
