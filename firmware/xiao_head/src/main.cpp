// Lumi head, XIAO ESP32-S3 Sense firmware: camera stream over Wi-Fi, plus a USB serial test interface.
//
// USB serial commands, one per line (also on the Wi-Fi control port, TCP 8100, see below):
//   status          print the status JSON
//   snap            send one JPEG: "\nJPEG <bytes>\n", the bytes, then "\nEND\n" (see pc/usb_snapshot.py)   [USB only]
//   fs <name>       frame size: qvga vga svga xga hd sxga uxga
//   q <4..63>       JPEG quality, lower is better
//   servo test      read the signal pin back while the pulses run (width, period, verdict): is the XIAO's output good?
//   servo <deg>     move the servo on D4 to 30..150 deg (first command starts the pulses at 90); servo speed <deg/s>; servo off; servo = state
//   uart ping <n> [len]   n numbered lines to the face board on D6/D7, which echoes them (firmware/face_board_echo); JSON result
//   uart baud <n>         switch both ends of the link to n baud (default 115200)
//   face <command>        send a line to the face board and print its reply, e.g. face E happy, face G 40 -10, face TALK 1 (list in firmware/face_board/src/main.cpp);
//                         touch events from the face board print as "FACE EV ...". Also over Wi-Fi: http://lumi-head.local/face?c=E%20happy
//   tone [hz] [ms] [vol%]   sine through the MAX98357A amp on D0/D1/D2 (default 440 Hz, 500 ms, 25 %; 100..4000 Hz, up to 3000 ms, up to 60 %). Also http://lumi-head.local/tone?hz=440&ms=500&v=25
//   level           1 s of microphone: RMS, peak and DC offset as JSON ("ERR mic busy" while a client is on TCP 8101)
//   rec <ms>        record 100..20000 ms of 16 kHz mono PCM: "\nPCM <bytes> <rate>\n", the bytes, "\nEND\n" (see pc/mic_record.py)   [USB only; "ERR mic busy" while a client is on 8101]
//   ver             "OK lumi-head link 1"
//   vol <0..100>    speech volume for TCP 8102 playback (default 40; 100 = 60 % of full scale, the AUDIO_MAX_VOLUME cap)
//   spk             speaker state JSON: playing, buffered_ms, underruns, volume, client, amp_on
//   spk stop        flush the speaker buffer and stop the sound now (barge-in)
//
// Wi-Fi ports (protocol "Lumi link v1", details in src/link.h; one client per port, a new connection replaces the old one):
//   80     HTTP: / (test page), /status, /capture, /control, /face?c=..., /tone?hz=&ms=&v=, /servo?deg=90&speed=60 | /servo?off=1
//   81     HTTP: /stream (MJPEG)
//   8100   control: the commands above as text lines, one reply line each; "EV HELLO lumi-link 1" on connect; events
//          "EV FACE <face event>", "EV SPK START", "EV SPK END". snap and rec answer "ERR usb only".
//   8101   microphone: raw s16le mono 16 kHz from connect on
//   8102   speaker: the PC writes raw s16le mono 16 kHz; the face mouth follows the loudness while it plays
//   3232   OTA update (ArduinoOTA, hostname lumi-head), only when built with LUMI_OTA_PASSWORD set (see platformio.ini)
//
// Wi-Fi details: firmware/config/.env. Without them the camera still works over USB.
#include <Arduino.h>
#include <ESPmDNS.h>
#include <WiFi.h>

#include "audio.h"
#include "camera.h"
#include "esp_camera.h"
#include "link.h"
#include "mic.h"
#include "ota.h"
#include "secrets.h"
#include "servo.h"
#include "uartlink.h"
#include "web.h"

static const char *HOSTNAME = "lumi-head";
static bool s_webStarted = false;
static bool s_linkStarted = false;
static bool s_wifiWasUp = false;

static void printStatus(Print &out) {
  static char json[STATUS_JSON_SIZE];  // static: loop() is the only caller, and its stack is only 8 kB
  statusJson(json, sizeof(json));
  out.println(json);
}

static void sendSnapshot() {
  camera_fb_t *fb = esp_camera_fb_get();
  if (!fb) {
    Serial.println("ERR no frame");
    return;
  }
  size_t frameLen = cameraJpegLength(fb->buf, fb->len);
  Serial.printf("\nJPEG %u\n", (unsigned)frameLen);
  size_t sent = 0;
  uint32_t lastProgress = millis();
  while (sent < frameLen && millis() - lastProgress < 3000) {
    size_t chunk = frameLen - sent;
    if (chunk > 512) chunk = 512;
    size_t n = Serial.write(fb->buf + sent, chunk);
    if (n > 0) {
      sent += n;
      lastProgress = millis();
    } else {
      delay(1);
    }
  }
  Serial.flush();
  esp_camera_fb_return(fb);
  Serial.print("\nEND\n");
}

// rec <ms>: "\nPCM <bytes> <rate>\n", the raw int16 little-endian mono samples, then "\nEND\n" (see pc/mic_record.py).
// The caller holds the mic (micAcquire).
static void sendRecording(uint32_t ms) {
  if (!micReady()) {
    Serial.println("ERR mic not started");
    return;
  }
  size_t total = (size_t)MIC_SAMPLE_RATE * 2 * ms / 1000;
  total &= ~(size_t)1;
  Serial.printf("\nPCM %u %d\n", (unsigned)total, MIC_SAMPLE_RATE);
  uint8_t buf[512];
  size_t sent = 0;
  while (sent < total) {
    size_t want = total - sent < sizeof(buf) ? total - sent : sizeof(buf);
    size_t n = micRead(buf, want);
    if (n == 0) break;  // mic stalled: the PC sees a short transfer and reports it
    size_t off = 0;
    uint32_t lastProgress = millis();
    while (off < n && millis() - lastProgress < 3000) {
      size_t w = Serial.write(buf + off, n - off);
      if (w > 0) {
        off += w;
        lastProgress = millis();
      } else {
        delay(1);
      }
    }
    sent += n;
  }
  Serial.flush();
  Serial.print("\nEND\n");
}

static void printMicLevel(uint32_t ms, Print &out) {
  float rms, dc;
  int peak;
  if (micLevel(ms, &rms, &peak, &dc)) {
    out.printf("{\"mic_rms\":%.1f,\"mic_peak\":%d,\"mic_dc\":%.1f,\"ms\":%u}\n", (double)rms, peak, (double)dc, (unsigned)ms);
  } else {
    out.println("ERR mic not started or no samples");
  }
}

// One command line from USB (usb = true) or from the Wi-Fi control port. Prints exactly one reply line to out, except
// for the binary USB transfers (snap, rec). preHandled: the link task has already acted on "spk stop".
static void handleCommand(String line, Print &out, bool usb, bool preHandled) {
  line.trim();
  if (line == "status") {
    printStatus(out);
  } else if (line == "ver") {
    out.printf("OK lumi-head link %d\n", LINK_VERSION);
  } else if (line == "vol" || line.startsWith("vol ")) {
    String arg = line.length() > 4 ? line.substring(4) : "";
    arg.trim();
    if (arg.length() == 0 || !isDigit(arg[0]) || arg.toInt() > 100) {
      out.println("ERR vol needs 0..100");
    } else {
      audioSetVolume((int)arg.toInt());
      out.printf("OK vol %d\n", audioVolume());
    }
  } else if (line == "spk") {
    char json[160];
    audioStateJson(json, sizeof(json));
    out.println(json);
  } else if (line == "spk stop") {
    if (!preHandled) audioSpeakerStop();
    out.println("OK");
  } else if (line == "servo" || line.startsWith("servo ")) {
    String arg = line.length() > 6 ? line.substring(6) : "";
    arg.trim();
    if (arg == "off") {
      servoOff();
      out.println("OK servo off (no pulses)");
    } else if (arg == "test") {
      servoSelfTest(out);
    } else if (arg.startsWith("speed ")) {
      servoSetSpeed(arg.substring(6).toFloat());
      out.println("OK");
    } else if (arg.length() > 0 && (isDigit(arg[0]) || arg[0] == '.')) {
      servoMove(arg.toFloat());
      out.printf("OK servo target %.1f deg (limits %d..%d)\n", (double)servoTarget(), SERVO_LIMIT_MIN_DEG, SERVO_LIMIT_MAX_DEG);
    } else {
      bool active;
      float pos, target;
      servoSnapshot(&active, &pos, &target);
      out.printf("{\"servo_active\":%s,\"servo_pos\":%.1f,\"servo_target\":%.1f}\n", active ? "true" : "false", (double)pos, (double)target);
    }
  } else if (line == "uart" || line.startsWith("uart ")) {
    uartLinkCommand(line.length() > 4 ? line.substring(5) : "", out);
  } else if (line == "face" || line.startsWith("face ")) {
    uartLinkCommand(line, out);
  } else if (line == "tone" || line.startsWith("tone ")) {
    long hz = 440, ms = 500, vol = 25;
    sscanf(line.c_str() + 4, "%ld %ld %ld", &hz, &ms, &vol);
    out.println(audioTone((uint16_t)hz, (uint16_t)ms, (uint8_t)vol) ? "OK tone played" : "ERR tone: hz 100..4000, ms 50..3000, vol 1..60, or the I2S driver did not start");
  } else if (line == "level") {
    if (!micAcquire()) {
      out.println("ERR mic busy");
    } else {
      printMicLevel(1000, out);
      micRelease();
    }
  } else if (line.startsWith("rec ")) {
    long ms = line.substring(4).toInt();
    if (!usb) {
      out.println("ERR usb only");
    } else if (ms < 100 || ms > 20000) {
      out.println("ERR rec needs 100..20000 ms");
    } else if (!micAcquire()) {
      out.println("ERR mic busy");
    } else {
      sendRecording((uint32_t)ms);
      micRelease();
    }
  } else if (line == "snap") {
    if (usb) {
      sendSnapshot();
    } else {
      out.println("ERR usb only");
    }
  } else if (line.startsWith("fs ")) {
    out.println(cameraSetFrameSize(line.substring(3).c_str()) ? "OK" : "ERR frame size");
  } else if (line.startsWith("q ")) {
    out.println(cameraSetQuality(line.substring(2).toInt()) ? "OK" : "ERR quality");
  } else if (line.length() > 0) {
    out.println("ERR unknown command");
  }
}

static void handleLinkCommand(const String &line, Print &out, bool preHandled) { handleCommand(line, out, false, preHandled); }

static void pollSerial() {
  static String line;
  while (Serial.available()) {
    char c = (char)Serial.read();
    if (c == '\n') {
      handleCommand(line, Serial, true, false);
      line = "";
    } else if (line.length() < 64) {
      line += c;
    }
  }
}

// Mouth follows the speaker: the player task only publishes a level, the UART commands are sent from here because
// uartLinkSend waits for the face board's reply and takes the link lock.
static void mouthSync() {
  static const uint32_t MIN_INTERVAL_MS = 66;
  static const int MIN_STEP = 5;
  static bool mouthHeld = false;     // a MOUTH n went out and has not been released yet
  static bool giveUp = false;        // the face board did not answer: no more MOUTH lines in this playback
  static uint32_t playCount = 0;
  static uint32_t lastSend = 0;
  static int lastLevel = -100;
  static int releaseTries = 0;

  if (audioPlaying()) {
    if (audioPlayCount() != playCount) {  // a new playback: try the face board again
      playCount = audioPlayCount();
      giveUp = false;
      releaseTries = 0;
    }
    if (giveUp || millis() - lastSend < MIN_INTERVAL_MS) return;
    int level = audioMouthLevel();
    if (abs(level - lastLevel) < MIN_STEP) return;
    lastSend = millis();
    char cmd[16];
    snprintf(cmd, sizeof(cmd), "MOUTH %d", level);
    String reply;
    if (uartLinkSend(String(cmd), reply, 100)) {
      lastLevel = level;
      mouthHeld = true;
    } else {
      giveUp = true;  // a missing face board would otherwise cost 100 ms of loop() per line
    }
  } else if (mouthHeld) {
    String reply;
    if (uartLinkSend("MOUTH -1", reply, 100) || ++releaseTries >= 3) {
      mouthHeld = false;
      releaseTries = 0;
      lastLevel = -100;
    }
  }
}

static void pollWifi() {
  bool up = WiFi.status() == WL_CONNECTED;
  if (up && !s_wifiWasUp) {
    Serial.printf("Wi-Fi up: http://%s/  (http://%s.local/), RSSI %d dBm\n", WiFi.localIP().toString().c_str(), HOSTNAME, (int)WiFi.RSSI());
    MDNS.begin(HOSTNAME);
    if (!s_webStarted) {
      s_webStarted = webBegin();
      if (!s_webStarted) Serial.println("ERR web server did not start");
    }
    if (!s_linkStarted) {
      s_linkStarted = linkBegin(handleLinkCommand);
      bool micOk = micStreamBegin();
      if (s_linkStarted && micOk) {
        Serial.printf("Link: control %d, mic %d, speaker %d (lumi-link %d)\n", LINK_PORT_CONTROL, LINK_PORT_MIC, LINK_PORT_SPK, LINK_VERSION);
      } else {
        Serial.printf("ERR link did not fully start (sockets %s, mic stream %s)\n", s_linkStarted ? "ok" : "failed", micOk ? "ok" : "failed");
      }
    }
    otaBegin();
  } else if (!up && s_wifiWasUp) {
    Serial.println("Wi-Fi down, reconnecting");
  }
  s_wifiWasUp = up;
}

void setup() {
  pinMode(LED_BUILTIN, OUTPUT);
  digitalWrite(LED_BUILTIN, HIGH);  // active LOW: off
  Serial.begin(115200);
  delay(1500);  // give the host time to open the USB serial port

  Serial.println();
  Serial.println("Lumi head: XIAO camera firmware");
  Serial.printf("Chip: %s rev %d, flash %u MB, PSRAM %u bytes\n", ESP.getChipModel(), (int)ESP.getChipRevision(),
                (unsigned)(ESP.getFlashChipSize() / (1024 * 1024)), (unsigned)ESP.getPsramSize());

  if (cameraBegin()) {
    Serial.printf("Camera: %s (PID 0x%04x), %s, quality %d\n", cameraSensorName(), (unsigned)cameraSensorPid(), cameraFrameSizeName(), cameraQuality());
  } else {
    Serial.printf("Camera: NOT FOUND, init error 0x%x. Check that the camera board is seated, with USB unplugged.\n", cameraError());
  }

  uartLinkBegin();
  Serial.println(micBegin() ? "Mic: PDM 16 kHz mono on GPIO42/41" : "Mic: I2S PDM did not start");
  Serial.println(audioBegin() ? "Speaker: player ready (MAX98357A on D0/D1/D2, amp off until there is sound)" : "Speaker: player did not start");
  otaReport();

  if (strlen(WIFI_SSID) > 0) {
    WiFi.mode(WIFI_STA);
    WiFi.setHostname(HOSTNAME);
    WiFi.setSleep(false);  // modem sleep costs a lot of stream throughput
    WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
    Serial.printf("Wi-Fi: connecting to \"%s\"\n", WIFI_SSID);
  } else {
    Serial.println("Wi-Fi: no details in firmware/config/.env, USB only");
  }
}

void loop() {
  pollSerial();
  pollWifi();
  uartLinkPoll();
  linkPoll();
  mouthSync();
  servoUpdate();
  otaHandle();

  // Heartbeat: a short LED flash once a second.
  uint32_t phase = millis() % 1000;
  digitalWrite(LED_BUILTIN, phase < 100 ? LOW : HIGH);
  delay(5);
}
