// Lumi face board (Waveshare ESP32-S3-Touch-LCD-2.1B): animated face, controlled by the XIAO over UART.
//
// Link: XIAO D6 (TX) -> this board RXD (GPIO44), XIAO D7 (RX) <- this board TXD (GPIO43), common GND (docs/bench_wiring_2026-11-15.png).
// Pins per docs/HARDWARE.md (VERIFY against the Waveshare wiki). 115200 baud 8N1 at power-up.
//
// Commands, one per line ('\n'), case-insensitive. Every command is answered with one line starting "OK" or "ERR":
//   E <name>          emotion: neutral happy love surprised (or wow) sad angry sleepy dizzy wink cool laugh
//   G <x> <y>         gaze, -100..100 each (x right, y down); held 5 s, then idle wandering resumes
//   BLINK             blink once
//   THINK <0|1> [ms]  the thinking face (eyes up and scanning, brows swapping, finger tapping the chin); ends by itself
//   LISTEN <0|1> [ms] the listening ring at the rim of the display (pulses); goes out by itself
//   TALK <0|1>        mouth chatters while 1
//   MOUTH <0..100>    fixed mouth opening; -1 hands the mouth back to the emotion
//   AUTO <0|1>        idle blinking and gaze wandering (default 1)
//   BL <0..100>       backlight
//   DEMO              33 s tour of all eleven faces, then neutral
//   TOUCH <gesture>   simulate a touch gesture (see the table above)
//   STAT              fps, emotion, gaze, uptime
//   VER, PING         identify / liveness ("OK face_board 2 ota")
//   OTA BEGIN <bytes> <md5> | OTA ABORT | OTA STAT   firmware update over this UART, sent by the XIAO (src/ota_uart.cpp, frames in firmware/common/lumi_ota/lumi_ota_proto.h)
//   P<digits>...      echoed unchanged (the T7 link test: XIAO "uart ping")
//   #BAUD <n>         "#OK <n>", then switch to n baud; falls back to 115200 after 5 s without traffic
// Events sent to the XIAO on their own:
//   EV DOWN x y       finger down        EV UP    finger up
//   EV TAP x y        short touch        EV LONG x y  held for 0.8 s
//   EV READY          after boot
// The face reacts to touch on its own (the meaning of each touch is in the table below) and also reports it:
//   tap                      happy                  EV TAP x y n   (n = taps within the last 5 s)
//   double tap (< 0.45 s)    wink                   EV DOUBLE
//   4..6 taps within 5 s     surprised ("hey!")
//   7 or more taps in 5 s    ANGRY for 5 s          EV MAD       (more taps while angry keep it angry)
//   hold still for 0.8 s, or move one finger slowly (stroking)   love ("petting")   EV LONG x y, EV STROKE, EV PET
//   swipe left / right       love (stroking)        EV SWIPE LEFT|RIGHT
//   swipe up                 cool (sunglasses)      EV SWIPE UP
//   swipe down               sleepy for 5 s         EV SWIPE DOWN
//   two or more fingers, or scratching (4 fast back-and-forth strokes within 1 s)   LAUGH while it lasts   EV TICKLE MULTI|SCRATCH, EV TICKLE_END
//   no touch and no command for 2 min   gets lonely (sad), a touch cheers it up (happy)   EV LONELY / EV CHEER
//   no touch and no command for 5 min   falls asleep (sleepy), a touch wakes it (surprised)   EV SLEEP / EV WAKE
// IMU: shaking the head (4 or more fast alternating jolts in about a second) or spinning it makes it dizzy   EV SHAKE, EV DIZZY_END
// TOUCH <tap|double|mad|tickle|pet|stroke|swipeleft|swiperight|swipeup|swipedown|sleep|lonely|wake|shake> plays the same reaction without a finger.
//   IMU     prints accelerometer (g), gyro (deg/s), the dizziness meter and the peak jolt since the last IMU
//   IDLE <sad_s> <sleep_s>   change the lonely / sleepy timers (default 120 and 300 s)
//
// USB serial ("USB" port) is for logs only and must never block: the USB write timeout is 0.
#include <Arduino.h>
#include <esp_lcd_panel_ops.h>
#include <esp_lcd_panel_rgb.h>
#include <strings.h>

#include "face.h"
#include "ota_uart.h"
#include "vendor/Display_ST7701.h"
#include "vendor/Gyro_QMI8658.h"
#include "vendor/I2C_Driver.h"
#include "vendor/TCA9554PWR.h"
#include "vendor/Touch_CST820.h"

static const int UART_RX_PIN = 44;  // this board RXD
static const int UART_TX_PIN = 43;  // this board TXD
static const uint32_t DEFAULT_BAUD = 115200;
static const uint32_t FALLBACK_MS = 5000;
static const uint32_t FRAME_MS = 33;

static uint32_t s_baud = DEFAULT_BAUD;
static uint32_t s_lastRxMs = 0;
static String s_line;
static bool s_overflow = false;

static uint32_t s_demoUntil = 0, s_demoNext = 0;
static int s_demoStep = 0;

static uint16_t *s_fb[2] = {nullptr, nullptr};
static int s_back = 1;  // the buffer we draw into; the other one is on screen
static SemaphoreHandle_t s_vsync = nullptr;
static uint32_t s_frames = 0, s_fpsFrames = 0, s_fpsStart = 0;
static float s_fps = 0;
static float s_lastRenderMs = 0;

static bool IRAM_ATTR onVsync(esp_lcd_panel_handle_t, const esp_lcd_rgb_panel_event_data_t *, void *) {
  BaseType_t woken = pdFALSE;
  xSemaphoreGiveFromISR(s_vsync, &woken);
  return woken == pdTRUE;
}

// ---------------------------------------------------------------- UART protocol
static void reply(const String &s) {
  Serial1.print(s);
  Serial1.print('\n');
}

static void event(const String &s) {
  if (otaUartActive()) return;  // nothing but the update frames and their acks on the wire while the firmware is being replaced
  reply(String("EV ") + s);
}

// ---------------------------------------------------------------- what a touch means
static uint32_t s_lastInteract = 0;
static bool s_sleeping = false, s_lonely = false;
static uint32_t s_sadMs = 120000, s_sleepMs = 300000;
static float s_dizzy = 0, s_gl[3] = {0, 0, 1}, s_hpMax = 0, s_gyroMag = 0, s_acc[3] = {0, 0, 0}, s_gyr[3] = {0, 0, 0};
static bool s_dizzyOn = false;
static int s_peakSign[3] = {0, 0, 0};
static uint32_t s_peakMs[3] = {0, 0, 0}, s_lastImu = 0;
static uint32_t s_madUntil = 0;
static uint32_t s_tapT[8] = {0};
static int s_tapHead = 0;
static uint32_t s_tickleLast = 0;
static bool s_tickling = false;
static uint8_t s_maxPts = 0;

static int tapsWithin(uint32_t now, uint32_t ms) {
  int n = 0;
  for (int i = 0; i < 8; i++)
    if (s_tapT[i] && now - s_tapT[i] <= ms) n++;
  return n;
}

static void onTap(int x, int y, uint32_t now) {
  s_lastInteract = now;
  if (s_madUntil > now) {                      // already furious: more taps keep it that way
    s_madUntil = now + 3000;
    faceReact(EMO_ANGRY, 3000);
    event(String("TAP ") + x + " " + y + " mad");
    return;
  }
  uint32_t prev = 0;
  for (int i = 0; i < 8; i++)
    if (s_tapT[i] > prev) prev = s_tapT[i];
  s_tapT[s_tapHead++ & 7] = now;
  int n = tapsWithin(now, 5000);
  event(String("TAP ") + x + " " + y + " " + n);
  if (n >= 7) {
    s_madUntil = now + 5000;
    faceReact(EMO_ANGRY, 5000);
    event("MAD");
    for (int i = 0; i < 8; i++) s_tapT[i] = 0;
  } else if (n >= 4) {
    faceReact(EMO_SURPRISED, 900);
  } else if (prev && now - prev < 450) {   // two taps in quick succession
    event("DOUBLE");
    faceReact(EMO_WINK, 1500);
  } else {
    faceReact(EMO_HAPPY, 1500);
    faceBlink();
  }
}

static void onPet(uint32_t now) {
  s_lastInteract = now;
  if (s_madUntil > now) return;
  faceReact(EMO_LOVE, 2500);
  event("PET");
}

static void onSwipe(const char *dir, uint32_t now) {
  s_lastInteract = now;
  event(String("SWIPE ") + dir);
  if (s_madUntil > now) return;
  if (!strcmp(dir, "LEFT") || !strcmp(dir, "RIGHT")) faceReact(EMO_LOVE, 2200);
  else if (!strcmp(dir, "UP")) faceReact(EMO_COOL, 3500);
  else faceReact(EMO_SLEEPY, 5000);
}

static void onTickle(const char *why, uint32_t now) {
  s_lastInteract = now;
  if (!s_tickling) event(String("TICKLE ") + why);
  s_tickling = true;
  s_tickleLast = now;
  s_madUntil = 0;
  faceReact(EMO_LAUGH, 1800);
}

static void onWake(uint32_t now) {
  s_lastInteract = now;
  if (s_sleeping) {
    s_sleeping = false;
    faceClearReact();
    faceReact(EMO_SURPRISED, 900);
    event("WAKE");
  } else if (s_lonely) {
    s_lonely = false;
    faceClearReact();
    faceReact(EMO_HAPPY, 1800);
    event("CHEER");
  }
}

static void onLonely(uint32_t now) {
  s_lonely = true;
  s_lastInteract = now - s_sadMs;   // keeps the idle clock honest if it was simulated
  faceReact(EMO_SAD, 0x7FFFFFFF);
  event("LONELY");
}

static void onSleep(uint32_t now) {
  s_lonely = false;
  s_sleeping = true;
  s_lastInteract = now;
  faceReact(EMO_SLEEPY, 0x7FFFFFFF);
  event("SLEEP");
}

static bool parseInt(const String &s, long *out) {
  String t = s;
  t.trim();
  if (t.length() == 0) return false;
  char *end = nullptr;
  long v = strtol(t.c_str(), &end, 10);
  if (end == t.c_str() || *end != '\0') return false;
  *out = v;
  return true;
}

static void handleLine(String line) {
  line.trim();
  if (line.length() == 0) return;

  // T7 link test lines: P000123:ABC...  -> echo unchanged
  if (line.length() > 1 && (line[0] == 'P' || line[0] == 'p') && isDigit(line[1])) {
    reply(line);
    return;
  }

  if (line.startsWith("#BAUD ")) {
    long n;
    if (parseInt(line.substring(6), &n) && n >= 9600 && n <= 2000000) {
      Serial1.printf("#OK %ld\n", n);
      Serial1.flush();
      delay(5);
      Serial1.updateBaudRate((uint32_t)n);
      s_baud = (uint32_t)n;
      Serial.printf("baud -> %ld\n", n);
    } else {
      reply("#ERR baud");
    }
    return;
  }

  int sp = line.indexOf(' ');
  String cmd = sp < 0 ? line : line.substring(0, sp);
  String arg = sp < 0 ? "" : line.substring(sp + 1);
  arg.trim();
  cmd.toUpperCase();
  if (cmd == "OTA") {  // firmware update over the UART (src/ota_uart.cpp)
    String up = line;
    up.toUpperCase();
    otaUartLine(up);  // the md5 digits come back lower case inside otaUartLine
    return;
  }
  if (cmd != "STAT" && cmd != "PING" && cmd != "VER") s_lastInteract = millis();

  if (cmd == "E") {
    Emotion e;
    if (emotionFromName(arg.c_str(), &e)) {
      faceClearReact();
      s_sleeping = false;
      s_lonely = false;
      s_madUntil = 0;
      faceSetEmotion(e);
      reply("OK");
    } else {
      reply("ERR emotion (neutral happy love surprised sad angry sleepy dizzy wink cool laugh think)");
    }
  } else if (cmd == "G") {
    int sp2 = arg.indexOf(' ');
    long x, y;
    if (sp2 > 0 && parseInt(arg.substring(0, sp2), &x) && parseInt(arg.substring(sp2 + 1), &y)) {
      faceSetGaze(x / 100.0f, y / 100.0f);
      reply("OK");
    } else {
      reply("ERR usage: G <x> <y>, -100..100");
    }
  } else if (cmd == "THINK") {   // THINK 1 [ms]: the thinking face with the hand; it ends by itself after ms (default 30 s); THINK 0 ends it now
    long on = 0, ms = 30000;
    int sp3 = arg.indexOf(' ');
    if (parseInt(sp3 > 0 ? arg.substring(0, sp3) : arg, &on) && (on == 0 || on == 1) && (sp3 < 0 || (parseInt(arg.substring(sp3 + 1), &ms) && ms >= 500 && ms <= 120000))) {
      if (on) {
        s_sleeping = false;
        s_lonely = false;
        faceReact(EMO_THINK, (uint32_t)ms);
      } else if (faceShown() == EMO_THINK) {
        faceClearReact();
      }
      reply("OK");
    } else {
      reply("ERR usage: THINK <0|1> [ms 500..120000]");
    }
  } else if (cmd == "LISTEN") {   // LISTEN 1 [ms]: the ring at the rim, it goes out by itself after ms (default 15 s); LISTEN 0 turns it off now
    long on = 0, ms = 15000;
    int sp3 = arg.indexOf(' ');
    if (parseInt(sp3 > 0 ? arg.substring(0, sp3) : arg, &on) && (on == 0 || on == 1) && (sp3 < 0 || (parseInt(arg.substring(sp3 + 1), &ms) && ms >= 500 && ms <= 120000))) {
      faceSetListening(on == 1, (uint32_t)ms);
      reply("OK");
    } else {
      reply("ERR usage: LISTEN <0|1> [ms 500..120000]");
    }
  } else if (cmd == "BLINK") {
    faceBlink();
    reply("OK");
  } else if (cmd == "TALK") {
    long v;
    if (parseInt(arg, &v)) {
      faceSetTalking(v != 0);
      reply("OK");
    } else {
      reply("ERR usage: TALK <0|1>");
    }
  } else if (cmd == "MOUTH") {
    long v;
    if (parseInt(arg, &v)) {
      faceSetMouth(v < 0 ? -1.0f : v / 100.0f);
      reply("OK");
    } else {
      reply("ERR usage: MOUTH <0..100|-1>");
    }
  } else if (cmd == "AUTO") {
    long v;
    if (parseInt(arg, &v)) {
      faceSetAuto(v != 0);
      reply("OK");
    } else {
      reply("ERR usage: AUTO <0|1>");
    }
  } else if (cmd == "BL") {
    long v;
    if (parseInt(arg, &v) && v >= 0 && v <= 100) {
      LCD_Backlight = (uint8_t)v;  // remembered: the update screen-off restores it
      Set_Backlight(LCD_Backlight);
      reply("OK");
    } else {
      reply("ERR usage: BL <0..100>");
    }
  } else if (cmd == "STAT") {
    float gx, gy;
    faceGaze(&gx, &gy);
    float fillMs, copyMs;
    faceTimings(&fillMs, &copyMs);
    reply(String("OK fps=") + String(s_fps, 1) + " render_ms=" + String(s_lastRenderMs, 1) + " fill_ms=" + String(fillMs, 1) + " copy_ms=" + String(copyMs, 1) + " emo=" + emotionName(faceEmotion()) + " shown=" + emotionName(faceShown()) + " gaze=" +
          String(gx, 2) + "," + String(gy, 2) + " auto=" + (faceAuto() ? 1 : 0) + " maxpts=" + s_maxPts + " up_s=" + (millis() / 1000) + " cpu_mhz=" + ESP.getCpuFreqMHz() + " listen=" + (faceListening() ? 1 : 0));
  } else if (cmd == "DEMO") {
    s_demoStep = 0;
    s_demoNext = millis();
    s_demoUntil = millis() + 33000;
    reply("OK");
  } else if (cmd == "TOUCH") {
    uint32_t now = millis();
    String a = arg;
    a.toLowerCase();
    if (a == "tap") {
      onTap(240, 240, now);
    } else if (a == "double") {
      s_tapT[s_tapHead++ & 7] = now - 200;
      onTap(240, 240, now);
    } else if (a == "mad") {
      for (int i = 0; i < 7; i++) onTap(240, 240, now + i);
    } else if (a == "tickle") {
      onTickle("SIM", now);
    } else if (a == "pet" || a == "stroke") {
      onPet(now);
    } else if (a == "swipeleft") {
      onSwipe("LEFT", now);
    } else if (a == "swiperight") {
      onSwipe("RIGHT", now);
    } else if (a == "swipeup") {
      onSwipe("UP", now);
    } else if (a == "swipedown") {
      onSwipe("DOWN", now);
    } else if (a == "shake") {
      s_dizzy = 1.5f;
    } else if (a == "lonely") {
      onLonely(now);
    } else if (a == "sleep") {
      onSleep(now);
    } else if (a == "wake") {
      onWake(now);
    } else {
      reply("ERR usage: TOUCH <tap|double|mad|tickle|pet|stroke|swipeleft|swiperight|swipeup|swipedown|sleep|lonely|wake|shake>");
      return;
    }
    reply("OK");
  } else if (cmd == "IMU") {
    reply(String("OK acc_g=") + String(s_acc[0], 2) + "," + String(s_acc[1], 2) + "," + String(s_acc[2], 2) + " gyro_dps=" + String(s_gyr[0], 0) + "," +
          String(s_gyr[1], 0) + "," + String(s_gyr[2], 0) + " dizzy=" + String(s_dizzy, 2) + " peak_hp_g=" + String(s_hpMax, 2));
    s_hpMax = 0;
  } else if (cmd == "IDLE") {
    int sp2 = arg.indexOf(' ');
    long a1, a2;
    if (sp2 > 0 && parseInt(arg.substring(0, sp2), &a1) && parseInt(arg.substring(sp2 + 1), &a2) && a1 >= 5 && a2 > a1) {
      s_sadMs = (uint32_t)a1 * 1000;
      s_sleepMs = (uint32_t)a2 * 1000;
      reply("OK");
    } else {
      reply("ERR usage: IDLE <sad_seconds> <sleep_seconds>, sleep > sad >= 5");
    }
  } else if (cmd == "VER") {
    reply("OK face_board 3 ota");
  } else if (cmd == "PING") {
    reply("OK PONG");
  } else {
    reply("ERR unknown");
  }
}

static void pollUart() {
  if (otaUartActive()) {  // raw update frames, not lines
    static uint8_t blk[512];  // bulk reads: one call per 512 bytes instead of a lock per byte
    for (int n; otaUartActive() && (n = Serial1.available()) > 0;) {
      if (n > (int)sizeof(blk)) n = sizeof(blk);
      n = Serial1.read(blk, n);
      s_lastRxMs = millis();
      for (int i = 0; i < n && otaUartActive(); i++) otaUartFeed(blk[i]);
    }
    otaUartTick();
    if (!otaUartActive()) {
      s_line = "";
      s_overflow = false;
      s_lastRxMs = millis();
    }
    return;
  }
  while (Serial1.available()) {
    int c = Serial1.read();
    s_lastRxMs = millis();
    if (c == '\n') {
      if (!s_overflow) handleLine(s_line);
      s_line = "";
      s_overflow = false;
    } else if (c != '\r') {
      if (s_line.length() < 96) {
        s_line += (char)c;
      } else {
        s_overflow = true;
      }
    }
  }
  if (s_baud != DEFAULT_BAUD && millis() - s_lastRxMs > FALLBACK_MS) {
    s_baud = DEFAULT_BAUD;
    Serial1.updateBaudRate(s_baud);
    s_line = "";
    s_overflow = false;
    s_lastRxMs = millis();
    Serial.println("no traffic at the changed baud: back to 115200");
  }
}

// ---------------------------------------------------------------- touch polling
static bool s_down = false, s_longSent = false, s_ignoreUp = false;
static uint32_t s_downMs = 0;
static int s_downX = 0, s_downY = 0, s_lastX = 0, s_lastY = 0;
static uint8_t s_missed = 0;
static int s_prevX = 0, s_prevY = 0;
static uint32_t s_lastTouchPoll = 0;

// scratching = the finger goes back and forth quickly: count direction reversals of at least 25 px
struct Axis {
  int dir, ext;
};
static Axis s_ax[2];
static uint32_t s_revT[2][8];
static int s_revHead[2] = {0, 0};

static int s_pathLen = 0;               // finger travel in this touch, px
static uint32_t s_strokeUntil = 0;

static void resetScratch(int x, int y) {
  s_ax[0] = {0, x};
  s_ax[1] = {0, y};
  for (int a = 0; a < 2; a++)
    for (int i = 0; i < 8; i++) s_revT[a][i] = 0;
  s_pathLen = 0;
  s_strokeUntil = 0;
}

static void trackScratch(int x, int y, uint32_t now) {
  int v[2] = {x, y};
  for (int a = 0; a < 2; a++) {
    Axis &A = s_ax[a];
    int p = v[a];
    bool rev = false;
    if (A.dir == 0) {
      if (abs(p - A.ext) >= 30) {
        A.dir = p > A.ext ? 1 : -1;
        A.ext = p;
      }
    } else if (A.dir > 0) {
      if (p > A.ext) A.ext = p;
      else if (A.ext - p >= 30) { A.dir = -1; A.ext = p; rev = true; }
    } else {
      if (p < A.ext) A.ext = p;
      else if (p - A.ext >= 30) { A.dir = 1; A.ext = p; rev = true; }
    }
    if (rev) s_revT[a][s_revHead[a]++ & 7] = now;
  }
}

static int reversalsWithin(uint32_t now, uint32_t ms) {   // the larger count of the two axes, never their sum
  int best = 0;
  for (int a = 0; a < 2; a++) {
    int n = 0;
    for (int i = 0; i < 8; i++)
      if (s_revT[a][i] && now - s_revT[a][i] <= ms) n++;
    if (n > best) best = n;
  }
  return best;
}

// ---------------------------------------------------------------- IMU: shaking or spinning the head makes it dizzy
// Gravity is removed with a slow low-pass. Every fast alternating jolt (> 0.5 g, at least 60 ms apart on an axis) adds to a
// dizziness meter that drains over time; the meter and the limits below are first values, tune them on the bench with the IMU command.
static const float JOLT_G = 0.5f, JOLT_ADD = 0.28f, DRAIN_PER_S = 0.3f, GYRO_SPIN_DPS = 200.0f, DIZZY_ON = 1.0f, DIZZY_OFF = 0.3f;

static void pollImu(uint32_t now) {
  if (now - s_lastImu < 10) return;
  float dt = (now - s_lastImu) / 1000.0f;
  if (dt > 0.1f) dt = 0.1f;
  s_lastImu = now;
  getAccelerometer();
  getGyroscope();
  s_acc[0] = Accel.x; s_acc[1] = Accel.y; s_acc[2] = Accel.z;
  s_gyr[0] = Gyro.x;  s_gyr[1] = Gyro.y;  s_gyr[2] = Gyro.z;
  float hpMag = 0;
  for (int i = 0; i < 3; i++) {
    s_gl[i] += 0.04f * (s_acc[i] - s_gl[i]);
    float hp = s_acc[i] - s_gl[i];
    hpMag += hp * hp;
    if (fabsf(hp) > JOLT_G) {
      int sg = hp > 0 ? 1 : -1;
      if (sg != s_peakSign[i] && now - s_peakMs[i] >= 60) {
        s_peakSign[i] = sg;
        s_peakMs[i] = now;
        s_dizzy += JOLT_ADD;
      }
    }
  }
  hpMag = sqrtf(hpMag);
  if (hpMag > s_hpMax) s_hpMax = hpMag;
  s_gyroMag = sqrtf(s_gyr[0] * s_gyr[0] + s_gyr[1] * s_gyr[1] + s_gyr[2] * s_gyr[2]);
  if (s_gyroMag > GYRO_SPIN_DPS) s_dizzy += 1.5f * dt;
  s_dizzy -= DRAIN_PER_S * dt;
  if (s_dizzy < 0) s_dizzy = 0;
  if (s_dizzy > 1.6f) s_dizzy = 1.6f;

  if (!s_dizzyOn && s_dizzy >= DIZZY_ON) {
    s_dizzyOn = true;
    s_lastInteract = now;
    if (s_sleeping) { s_sleeping = false; faceClearReact(); }
    s_lonely = false;
    s_madUntil = 0;
    event("SHAKE");
  }
  if (s_dizzyOn) {
    if (s_dizzy >= DIZZY_OFF) {
      faceReact(EMO_DIZZY, 700);
      s_lastInteract = now;
    } else {
      s_dizzyOn = false;
      event("DIZZY_END");
    }
  }
}

static void pollTouch(uint32_t now) {
  if (now - s_lastTouchPoll < 20) return;
  s_lastTouchPoll = now;
  Touch_Read_Data();
  bool pressed = touch_data.points != 0;
  int x = touch_data.x, y = touch_data.y;
  uint8_t raw = touch_raw_points;
  touch_data.points = 0;
  touch_data.x = touch_data.y = 0;
  touch_data.gesture = NONE;
  if (raw > s_maxPts) s_maxPts = raw;

  if (pressed) {
    s_missed = 0;
    s_lastX = x;
    s_lastY = y;
    if (!s_down) {
      s_down = true;
      s_longSent = false;
      s_ignoreUp = false;
      s_downMs = now;
      s_downX = x;
      s_downY = y;
      resetScratch(x, y);
      s_prevX = x;
      s_prevY = y;
      s_lastInteract = now;
      event(String("DOWN ") + x + " " + y);
      if (s_sleeping || s_lonely) {   // the touch that wakes or cheers it up is not a tap
        onWake(now);
        s_ignoreUp = true;
      }
    }
    s_pathLen += abs(x - s_prevX) + abs(y - s_prevY);
    s_prevX = x;
    s_prevY = y;
    faceTouch(true, x, y);
    if (raw >= 2) onTickle("MULTI", now);
    trackScratch(x, y, now);
    if (reversalsWithin(now, 1000) >= 4) onTickle("SCRATCH", now);
    // slow movement of one finger = stroking = "love me": needs 60 px of travel at a gentle speed
    uint32_t dur = now - s_downMs;
    if (!s_tickling && !s_ignoreUp && dur >= 500 && s_pathLen >= 60 && s_pathLen * 1000UL / dur < 260) {
      if (now >= s_strokeUntil) {
        if (s_strokeUntil == 0) event("STROKE");
        onPet(now);
        s_strokeUntil = now + 1500;
      }
    }
    if (!s_longSent && !s_tickling && !s_ignoreUp && now - s_downMs >= 800 && abs(x - s_downX) + abs(y - s_downY) < 40) {
      s_longSent = true;
      event(String("LONG ") + x + " " + y);
      onPet(now);
    }
  } else if (s_down && ++s_missed >= 2) {   // two empty reads in a row = finger up
    s_down = false;
    uint32_t held = now - s_downMs;
    int dx = s_lastX - s_downX, dy = s_lastY - s_downY;
    event("UP");
    if (!s_ignoreUp && !s_tickling && !s_longSent && s_strokeUntil == 0) {
      if (held < 700 && (abs(dx) >= 80 || abs(dy) >= 80)) {
        if (abs(dx) >= abs(dy)) onSwipe(dx > 0 ? "RIGHT" : "LEFT", now);
        else onSwipe(dy > 0 ? "DOWN" : "UP", now);
      } else if (held < 500 && abs(dx) + abs(dy) < 40) {
        onTap(s_lastX, s_lastY, now);
      }
    }
  }

  if (s_tickling && now - s_tickleLast > 1200) {   // the scratching stopped
    s_tickling = false;
    faceReact(EMO_HAPPY, 1300);
    event("TICKLE_END");
  }
  if (!s_down && faceEmotion() == EMO_NEUTRAL && s_madUntil < now && !s_tickling) {
    uint32_t idle = now - s_lastInteract;
    if (!s_sleeping && !s_lonely && idle > s_sadMs) onLonely(now);
    else if (s_lonely && idle > s_sleepMs) onSleep(now);
  }
}

// ---------------------------------------------------------------- setup / loop
static void presentFrame() {
  xSemaphoreTake(s_vsync, 0);  // forget old vsyncs
  esp_lcd_panel_draw_bitmap(panel_handle, 0, 0, ESP_PANEL_LCD_WIDTH, ESP_PANEL_LCD_HEIGHT, s_fb[s_back]);
  s_back ^= 1;
  xSemaphoreTake(s_vsync, pdMS_TO_TICKS(40));  // the old buffer is free once the new one is being scanned
}

static void ioTask(void *) {
  for (;;) {
    pollUart();
    if (!otaUartActive()) {
      pollTouch(millis());
      pollImu(millis());
    }
    vTaskDelay(pdMS_TO_TICKS(1));
  }
}

void setup() {
  Serial.begin(115200);
  Serial.setTxTimeoutMs(0);  // logging must never stall the UART loop (see firmware/face_board_echo)
  delay(300);
  Serial.println("\nLumi face board");

  Serial1.setRxBufferSize(8192);  // room for one 4 KB update frame plus the next commands
  Serial1.setRxFIFOFull(32);  // interrupt at 32 of 128 FIFO bytes instead of 120: at 921600 baud 120 left 90 us before bytes were lost (update frames), 32 leaves about 1 ms
  Serial1.begin(s_baud, SERIAL_8N1, UART_RX_PIN, UART_TX_PIN);

  I2C_Init();
  TCA9554PWR_Init(0x00);
  QMI8658_Init();            // IMU
  Set_EXIO(EXIO_PIN8, Low);  // buzzer off
  LCD_Init();                // panel, touch, backlight

  void *b0 = nullptr, *b1 = nullptr;
  esp_lcd_rgb_panel_get_frame_buffer(panel_handle, 2, &b0, &b1);
  s_fb[0] = (uint16_t *)b0;
  s_fb[1] = (uint16_t *)b1;
  Serial.printf("frame buffers %p %p, psram free %u\n", b0, b1, (unsigned)ESP.getFreePsram());

  s_vsync = xSemaphoreCreateBinary();
  esp_lcd_rgb_panel_event_callbacks_t cbs = {};
  cbs.on_vsync = onVsync;
  esp_lcd_rgb_panel_register_event_callbacks(panel_handle, &cbs, nullptr);

  faceBegin();
  faceSetEmotion(EMO_HAPPY);
  s_lastRxMs = millis();
  s_lastInteract = millis();
  s_fpsStart = millis();
  event("READY");
  // UART and touch run on their own task so a long frame never delays a command or an echo.
  xTaskCreatePinnedToCore(ioTask, "io", 6144, nullptr, 3, nullptr, 0);
}

void loop() {
  static uint32_t lastFrame = 0;
  static uint32_t bootEnd = 0;
  uint32_t now = millis();

  if (otaUartActive()) {  // the firmware is being replaced: the last frame stays on the panel, no rendering
    delay(10);
    lastFrame = now;
    return;
  }

  if (now - lastFrame >= FRAME_MS) {
    float dt = (now - lastFrame) / 1000.0f;
    if (dt > 0.2f) dt = 0.2f;
    lastFrame = now;
    if (bootEnd == 0) bootEnd = now + 2500;
    if (bootEnd && now > bootEnd) {  // intro over: back to neutral unless a command already changed it
      if (faceEmotion() == EMO_HAPPY) faceSetEmotion(EMO_NEUTRAL);
      bootEnd = 0xFFFFFFFF;
    }
    if (s_demoUntil) {
      static const Emotion TOUR[11] = {EMO_HAPPY, EMO_LOVE, EMO_SURPRISED, EMO_SAD, EMO_ANGRY, EMO_SLEEPY, EMO_DIZZY, EMO_WINK, EMO_COOL, EMO_LAUGH, EMO_NEUTRAL};
      static const float GX[11] = {0.0f, 0.0f, 0.0f, -0.5f, 0.5f, 0.0f, 0.0f, 0.3f, 0.0f, 0.0f, 0.3f};
      static const float GY[11] = {0.0f, 0.0f, -0.3f, 0.3f, 0.0f, 0.2f, 0.0f, 0.0f, 0.0f, 0.0f, 0.0f};
      if (now >= s_demoUntil) {
        s_demoUntil = 0;
        faceSetTalking(false);
        faceSetEmotion(EMO_NEUTRAL);
      } else if (now >= s_demoNext) {
        int i = s_demoStep % 11;
        faceSetEmotion(TOUR[i]);
        faceSetGaze(GX[i], GY[i]);
        faceSetTalking(false);
        s_demoStep++;
        s_demoNext = now + 3000;
      }
    }
    faceUpdate(dt, now);
    uint32_t t0 = micros();
    faceRender(s_fb[s_back], s_back);
    s_lastRenderMs = (micros() - t0) / 1000.0f;
    presentFrame();
    s_frames++;
    s_fpsFrames++;
    if (now - s_fpsStart >= 2000) {
      s_fps = s_fpsFrames * 1000.0f / (now - s_fpsStart);
      s_fpsFrames = 0;
      s_fpsStart = now;
    }
  }
  delay(1);
}
