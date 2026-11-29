// Lumi face board (Waveshare ESP32-S3-Touch-LCD-2.1B): animated face, controlled by the XIAO over UART.
//
// Link: XIAO D6 (TX) -> this board RXD (GPIO44), XIAO D7 (RX) <- this board TXD (GPIO43), common GND (docs/bench_wiring_2026-11-15.png).
// Pins per docs/HARDWARE.md (VERIFY against the Waveshare wiki). 115200 baud 8N1 at power-up.
//
// Commands, one per line ('\n'), case-insensitive. Every command is answered with one line starting "OK" or "ERR":
//   E <name>          emotion: neutral happy sad angry surprised sleepy
//   G <x> <y>         gaze, -100..100 each (x right, y down); held 5 s, then idle wandering resumes
//   BLINK             blink once
//   TALK <0|1>        mouth chatters while 1
//   MOUTH <0..100>    fixed mouth opening; -1 hands the mouth back to the emotion
//   AUTO <0|1>        idle blinking and gaze wandering (default 1)
//   BL <0..100>       backlight
//   DEMO              24 s tour of all emotions, gaze and talking, then neutral
//   STAT              fps, emotion, gaze, uptime
//   VER, PING         identify / liveness
//   P<digits>...      echoed unchanged (the T7 link test: XIAO "uart ping")
//   #BAUD <n>         "#OK <n>", then switch to n baud; falls back to 115200 after 5 s without traffic
// Events sent to the XIAO on their own:
//   EV DOWN x y       finger down        EV UP    finger up
//   EV TAP x y        short touch        EV LONG x y  held for 0.8 s
//   EV READY          after boot
// The face also reacts to touch on its own (looks at the finger, smiles on a tap, looks surprised on a long press).
//
// USB serial ("USB" port) is for logs only and must never block: the USB write timeout is 0.
#include <Arduino.h>
#include <esp_lcd_panel_ops.h>
#include <esp_lcd_panel_rgb.h>
#include <strings.h>

#include "face.h"
#include "vendor/Display_ST7701.h"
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

static void event(const String &s) { reply(String("EV ") + s); }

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

  if (cmd == "E") {
    Emotion e;
    if (emotionFromName(arg.c_str(), &e)) {
      faceSetEmotion(e);
      reply("OK");
    } else {
      reply("ERR emotion (neutral happy sad angry surprised sleepy)");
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
      Set_Backlight((uint8_t)v);
      reply("OK");
    } else {
      reply("ERR usage: BL <0..100>");
    }
  } else if (cmd == "STAT") {
    float gx, gy;
    faceGaze(&gx, &gy);
    float fillMs, copyMs;
    faceTimings(&fillMs, &copyMs);
    reply(String("OK fps=") + String(s_fps, 1) + " render_ms=" + String(s_lastRenderMs, 1) + " fill_ms=" + String(fillMs, 1) + " copy_ms=" + String(copyMs, 1) + " emo=" + emotionName(faceEmotion()) + " gaze=" +
          String(gx, 2) + "," + String(gy, 2) + " auto=" + (faceAuto() ? 1 : 0) + " up_s=" + (millis() / 1000) + " cpu_mhz=" + ESP.getCpuFreqMHz());
  } else if (cmd == "DEMO") {
    s_demoStep = 0;
    s_demoNext = millis();
    s_demoUntil = millis() + 24000;
    reply("OK");
  } else if (cmd == "VER") {
    reply("OK face_board 1");
  } else if (cmd == "PING") {
    reply("OK PONG");
  } else {
    reply("ERR unknown");
  }
}

static void pollUart() {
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

// ---------------------------------------------------------------- touch
static bool s_down = false;
static bool s_longSent = false;
static uint32_t s_downMs = 0;
static int s_downX = 0, s_downY = 0, s_lastX = 0, s_lastY = 0;
static uint8_t s_missed = 0;
static uint32_t s_lastTouchPoll = 0;

static void pollTouch(uint32_t now) {
  if (now - s_lastTouchPoll < 20) return;
  s_lastTouchPoll = now;
  Touch_Read_Data();
  bool pressed = touch_data.points != 0;
  int x = touch_data.x, y = touch_data.y;
  touch_data.points = 0;
  touch_data.x = touch_data.y = 0;
  touch_data.gesture = NONE;

  if (pressed) {
    s_missed = 0;
    s_lastX = x;
    s_lastY = y;
    if (!s_down) {
      s_down = true;
      s_longSent = false;
      s_downMs = now;
      s_downX = x;
      s_downY = y;
      event(String("DOWN ") + x + " " + y);
    }
    faceTouch(true, x, y);
    if (!s_longSent && now - s_downMs >= 800) {
      s_longSent = true;
      event(String("LONG ") + x + " " + y);
      faceReact(EMO_SURPRISED, 1500);
    }
  } else if (s_down && ++s_missed >= 2) {  // two empty reads in a row = finger up
    s_down = false;
    uint32_t held = now - s_downMs;
    int moved = abs(s_lastX - s_downX) + abs(s_lastY - s_downY);
    event("UP");
    if (held < 500 && moved < 40 && !s_longSent) {
      event(String("TAP ") + s_lastX + " " + s_lastY);
      faceReact(EMO_HAPPY, 1500);
      faceBlink();
    }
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
    pollTouch(millis());
    vTaskDelay(pdMS_TO_TICKS(2));
  }
}

void setup() {
  Serial.begin(115200);
  Serial.setTxTimeoutMs(0);  // logging must never stall the UART loop (see firmware/face_board_echo)
  delay(300);
  Serial.println("\nLumi face board");

  Serial1.setRxBufferSize(2048);
  Serial1.begin(s_baud, SERIAL_8N1, UART_RX_PIN, UART_TX_PIN);

  I2C_Init();
  TCA9554PWR_Init(0x00);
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
  s_fpsStart = millis();
  event("READY");
  // UART and touch run on their own task so a long frame never delays a command or an echo.
  xTaskCreatePinnedToCore(ioTask, "io", 6144, nullptr, 3, nullptr, 0);
}

void loop() {
  static uint32_t lastFrame = 0;
  static uint32_t bootEnd = 0;
  uint32_t now = millis();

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
      static const Emotion TOUR[6] = {EMO_HAPPY, EMO_SURPRISED, EMO_SAD, EMO_ANGRY, EMO_SLEEPY, EMO_NEUTRAL};
      static const float GX[6] = {0.0f, 0.0f, -0.6f, 0.6f, 0.0f, 0.3f}, GY[6] = {0.0f, -0.4f, 0.3f, 0.0f, 0.2f, 0.0f};
      if (now >= s_demoUntil) {
        s_demoUntil = 0;
        faceSetTalking(false);
        faceSetEmotion(EMO_NEUTRAL);
      } else if (now >= s_demoNext) {
        int i = s_demoStep % 6;
        faceSetEmotion(TOUR[i]);
        faceSetGaze(GX[i], GY[i]);
        faceSetTalking(i == 5);
        if (i == 0 || i == 3) faceBlink();
        s_demoStep++;
        s_demoNext = now + 4000;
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
