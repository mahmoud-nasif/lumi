#include "faceota.h"

#include <Arduino.h>
#include <MD5Builder.h>
#include <Update.h>

#include "lumi_ota_proto.h"
#include "ota.h"
#include "uartlink.h"

static char s_nonce[33] = "";
static uint32_t s_nonceMs = 0;
static volatile bool s_busy = false;

static const uint32_t NONCE_LIFE_MS = 60000;
static const uint32_t UPDATE_BAUD = 921600;
static const uint32_t ACK_TIMEOUT_MS = 500, LAST_TIMEOUT_MS = 10000;  // a frame takes 45 ms on the wire and its flash write 105 ms at most (measured)
static const int TRIES = 4;

static String tokenFor(const char *nonce) {
  MD5Builder b;
  b.begin();
  b.add(String(nonce) + ":" + otaPassword());
  b.calculate();
  return b.toString();
}

static esp_err_t sendJson(httpd_req_t *req, const char *status, const String &json) {
  httpd_resp_set_status(req, status);
  httpd_resp_set_type(req, "application/json");
  return httpd_resp_send(req, json.c_str(), json.length());
}

static esp_err_t fail(httpd_req_t *req, const char *status, const String &why) {
  String e = why;
  e.replace("\"", "'");
  return sendJson(req, status, String("{\"ok\":false,\"error\":\"") + e + "\"}");
}

esp_err_t faceOtaGet(httpd_req_t *req) {
  bool enabled = strlen(otaPassword()) > 0;
  if (enabled) {
    for (int i = 0; i < 4; i++) snprintf(s_nonce + 8 * i, sizeof(s_nonce) - 8 * i, "%08x", (unsigned)esp_random());
    s_nonceMs = millis();
  }
  return sendJson(req, "200 OK", String("{\"face_ota\":true,\"enabled\":") + (enabled ? "true" : "false") + ",\"nonce\":\"" + (enabled ? s_nonce : "") + "\"}");
}

static bool isHex32(const char *s) {
  if (strlen(s) != 32) return false;
  for (int i = 0; i < 32; i++)
    if (!isxdigit((unsigned char)s[i])) return false;
  return true;
}

// Where the time of an update goes, reported in the answer and on USB.
struct Timing {
  uint32_t recvMs = 0;     // waiting for the next piece of the image from the PC (Wi-Fi)
  uint32_t ackMs = 0;      // from the last byte sent to the face board's answer (wire + its flash writes)
  uint32_t maxAckMs = 0;
  uint32_t retries = 0;
  uint32_t writeMs = 0;    // inside the UART write call (the wire time of the frames)
  uint32_t naks = 0, timeouts = 0;  // retries because the face board asked again / because it did not answer in time
  String face;             // what the face board reports in its "#D" line
};

// Send one frame and wait until the face board has stored it. true on success; done is set when the face board says "#D".
static bool sendFrame(const uint8_t *frame, size_t frameLen, uint16_t seq, bool last, bool *done, String &why, Timing &tm) {
  for (int attempt = 0; attempt < TRIES; attempt++) {
    if (attempt > 0) tm.retries++;
    uint32_t w0 = millis();
    uartLinkTransferWrite(frame, frameLen);
    uint32_t sentAt = millis();
    tm.writeMs += sentAt - w0;
    uint32_t start = millis(), limit = last ? LAST_TIMEOUT_MS : ACK_TIMEOUT_MS;
    String line;
    bool asked = false;
    while (millis() - start < limit) {
      if (!uartLinkTransferReadLine(line, limit - (millis() - start))) break;
      if (line.startsWith("#D")) {
        if (last) {
          *done = true;
          tm.face = line.length() > 3 ? line.substring(3) : String("");
          uint32_t w = millis() - sentAt;
          tm.ackMs += w;
          if (w > tm.maxAckMs) tm.maxAckMs = w;
          return true;
        }
      } else if (line.startsWith("#A ")) {
        if ((uint16_t)line.substring(3).toInt() == seq) {
          uint32_t w = millis() - sentAt;
          tm.ackMs += w;
          if (w > tm.maxAckMs) tm.maxAckMs = w;
          return true;
        }
      } else if (line.startsWith("#N ")) {
        tm.naks++;
        asked = true;
        break;  // damaged on the wire: send again
      } else if (line.startsWith("#F")) {
        why = String("face board: ") + line.substring(3);
        return false;
      }
    }
    if (!asked) tm.timeouts++;
  }
  if (why.length() == 0) why = String("no acknowledgement for frame ") + seq + " after " + TRIES + " tries";
  return false;
}

// Checks password, nonce, size and md5 of an update request (face board or XIAO). false: the answer has been sent, *err is its result.
static bool authorize(httpd_req_t *req, long maxSize, long *size, char *md5, size_t md5Size, esp_err_t *err) {
  if (strlen(otaPassword()) == 0) {
    *err = fail(req, "403 Forbidden", "updates are off: build the XIAO with LUMI_OTA_PASSWORD set");
    return false;
  }
  if (s_busy) {
    *err = fail(req, "409 Conflict", "an update is already running");
    return false;
  }
  char query[160], sizeS[16], token[40];
  if (httpd_req_get_url_query_str(req, query, sizeof(query)) != ESP_OK || httpd_query_key_value(query, "size", sizeS, sizeof(sizeS)) != ESP_OK ||
      httpd_query_key_value(query, "md5", md5, md5Size) != ESP_OK || httpd_query_key_value(query, "token", token, sizeof(token)) != ESP_OK) {
    *err = fail(req, "400 Bad Request", "use ?size=<bytes>&md5=<32 hex>&token=<...>");
    return false;
  }
  bool fresh = s_nonce[0] && millis() - s_nonceMs < NONCE_LIFE_MS;
  String want = fresh ? tokenFor(s_nonce) : String("");
  s_nonce[0] = 0;  // one try per nonce
  if (!fresh || want != String(token)) {
    *err = fail(req, "403 Forbidden", "wrong password or the nonce is too old (GET /face_ota again)");
    return false;
  }
  *size = atol(sizeS);
  if (*size < 100000 || *size > maxSize || (size_t)*size != req->content_len || !isHex32(md5)) {
    *err = fail(req, "400 Bad Request", String("size must be 100000..") + maxSize + " and equal Content-Length, md5 must be 32 hex digits");
    return false;
  }
  return true;
}

esp_err_t faceOtaPost(httpd_req_t *req) {
  long size = 0;
  char md5[40];
  esp_err_t early = ESP_OK;
  if (!authorize(req, 6000000, &size, md5, sizeof(md5), &early)) return early;

  s_busy = true;
  otaPauseServices(true);
  uint32_t t0 = millis(), baud = 0;
  uint8_t *chunk = (uint8_t *)malloc(lumiota::CHUNK_MAX);
  uint8_t *frame = (uint8_t *)malloc(lumiota::FRAME_MAX);
  uint32_t wantBaud = UPDATE_BAUD;  // ?baud=460800 asks for a slower line (the default is the fastest that passed the link test)
  {
    char q[160], b[12];
    if (httpd_req_get_url_query_str(req, q, sizeof(q)) == ESP_OK && httpd_query_key_value(q, "baud", b, sizeof(b)) == ESP_OK) {
      long v = atol(b);
      if (v >= 115200 && v <= 2000000) wantBaud = (uint32_t)v;
    }
  }
  String why;
  Timing tm;
  bool ok = false, done = false, linkHeld = false;
  if (!chunk || !frame) {
    why = "out of memory";
  } else if (!uartLinkTransferBegin(wantBaud, &baud)) {
    why = "the UART link is busy, try again";
  } else {
    linkHeld = true;
    char cmd[80];
    int n = snprintf(cmd, sizeof(cmd), "OTA BEGIN %ld %s\n", size, md5);
    uartLinkTransferWrite((const uint8_t *)cmd, (size_t)n);
    String line;
    if (!uartLinkTransferReadLine(line, 3000) || line != "OK OTA READY") {
      why = String("the face board did not accept the update: ") + (line.length() ? line : String("no reply (face firmware older than the OTA version, or the UART is not wired?)"));
    } else {
      Serial.printf("face OTA: %ld bytes at %u baud\n", size, (unsigned)baud);
      long left = size;
      uint16_t seq = 0;
      ok = true;
      while (left > 0 && ok) {
        size_t want = left < (long)lumiota::CHUNK_MAX ? (size_t)left : lumiota::CHUNK_MAX, got = 0;
        int idle = 0;
        uint32_t recvStart = millis();
        while (got < want) {
          int r = httpd_req_recv(req, (char *)chunk + got, want - got);
          if (r > 0) {
            got += (size_t)r;
            idle = 0;
          } else if (r == HTTPD_SOCK_ERR_TIMEOUT && ++idle < 4) {
            continue;
          } else {
            why = "the upload from the PC stopped";
            ok = false;
            break;
          }
        }
        if (!ok) break;
        tm.recvMs += millis() - recvStart;
        size_t fl = lumiota::encodeFrame(frame, seq, chunk, want);
        ok = sendFrame(frame, fl, seq, left == (long)want, &done, why, tm);
        left -= (long)want;
        seq++;
      }
      ok = ok && done;
      if (!ok && why.length() == 0) why = "the face board did not confirm the finished image";
    }
  }
  if (!ok && linkHeld) {
    const char *abortCmd = "OTA ABORT\n";
    uartLinkTransferWrite((const uint8_t *)abortCmd, strlen(abortCmd));
  }
  if (linkHeld) uartLinkTransferEnd();
  free(chunk);
  free(frame);
  otaPauseServices(false);
  s_busy = false;
  float secs = (millis() - t0) / 1000.0f;
  if (!ok) {
    Serial.printf("face OTA failed: %s\n", why.c_str());
    return fail(req, "502 Bad Gateway", why);
  }
  Serial.printf("face OTA done in %.1f s (PC upload wait %u ms, face board answers %u ms, slowest %u ms, %u repeated frames = %u asked again + %u timed out; face: %s), the face board restarts\n", (double)secs,
                (unsigned)tm.recvMs, (unsigned)tm.ackMs, (unsigned)tm.maxAckMs, (unsigned)tm.retries, (unsigned)tm.naks, (unsigned)tm.timeouts, tm.face.c_str());
  tm.face.replace("\"", "'");
  char json[320];
  snprintf(json, sizeof(json),
           "{\"ok\":true,\"bytes\":%ld,\"baud\":%u,\"seconds\":%.1f,\"pc_wait_ms\":%u,\"write_ms\":%u,\"ack_ms\":%u,\"ack_max_ms\":%u,\"retries\":%u,\"asked_again\":%u,\"timed_out\":%u,\"face\":\"%s\"}",
           size, (unsigned)baud, (double)secs, (unsigned)tm.recvMs, (unsigned)tm.writeMs, (unsigned)tm.ackMs, (unsigned)tm.maxAckMs, (unsigned)tm.retries, (unsigned)tm.naks, (unsigned)tm.timeouts, tm.face.c_str());
  return sendJson(req, "200 OK", String(json));
}

// POST /xiao_ota: the XIAO's own update over HTTP (same token as the face board update). The PC connects out to the XIAO, so it works
// where ArduinoOTA's connect-back does not (WSL2 behind NAT, a PC firewall). The image goes to the other app slot; a failed or broken
// upload leaves the running firmware in place. On success the XIAO restarts a moment after the answer.
esp_err_t xiaoOtaPost(httpd_req_t *req) {
  long size = 0;
  char md5[40];
  esp_err_t early = ESP_OK;
  if (!authorize(req, 3200000, &size, md5, sizeof(md5), &early)) return early;
  s_busy = true;
  otaPauseServices(true);
  String why;
  uint8_t *chunk = (uint8_t *)malloc(lumiota::CHUNK_MAX);
  bool ok = false;
  if (!chunk) {
    why = "out of memory";
  } else if (!Update.begin((size_t)size, U_FLASH)) {
    why = String("Update.begin: ") + Update.errorString();
  } else {
    Update.setMD5(md5);
    long left = size;
    ok = true;
    while (left > 0 && ok) {
      size_t want = left < (long)lumiota::CHUNK_MAX ? (size_t)left : lumiota::CHUNK_MAX, got = 0;
      int idle = 0;
      while (got < want) {
        int r = httpd_req_recv(req, (char *)chunk + got, want - got);
        if (r > 0) {
          got += (size_t)r;
          idle = 0;
        } else if (r == HTTPD_SOCK_ERR_TIMEOUT && ++idle < 4) {
          continue;
        } else {
          why = "the upload from the PC stopped";
          ok = false;
          break;
        }
      }
      if (!ok) break;
      if (Update.write(chunk, want) != want) {
        why = String("flash write: ") + Update.errorString();
        ok = false;
        break;
      }
      left -= (long)want;
    }
    if (ok && !Update.end(false)) {
      why = String("image check: ") + Update.errorString();  // wrong size or MD5
      ok = false;
    }
    if (!ok) Update.abort();
  }
  free(chunk);
  if (!ok) {
    otaPauseServices(false);
    s_busy = false;
    Serial.printf("XIAO OTA failed: %s\n", why.c_str());
    return fail(req, "502 Bad Gateway", why);
  }
  Serial.println("XIAO OTA: image stored and checked, restarting");
  esp_err_t res = sendJson(req, "200 OK", String("{\"ok\":true,\"bytes\":") + size + ",\"restarting\":true}");
  delay(400);
  ESP.restart();
  return res;
}
