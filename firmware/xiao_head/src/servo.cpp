#include "servo.h"

#include <Arduino.h>
#include <driver/gpio.h>
#include <esp_timer.h>

static const int PWM_BITS = 14;
static const int PWM_HZ = 50;

static bool s_attached = false;
static bool s_attachOk = true;  // result of the last ledcAttach (false: the LEDC could not give out a channel or the frequency)
static float s_pos = 90;
static float s_target = 90;
static float s_speed = 60;  // deg/s
static uint32_t s_lastTick = 0;

// loop() ramps the servo while the HTTP task (/servo) may move it: every public call holds this lock.
static SemaphoreHandle_t servoMutex() {
  static SemaphoreHandle_t m = xSemaphoreCreateMutex();  // thread-safe local static: made on first use
  return m;
}

namespace {
struct ServoLock {
  ServoLock() { xSemaphoreTake(servoMutex(), portMAX_DELAY); }
  ~ServoLock() { xSemaphoreGive(servoMutex()); }
};
}  // namespace

static void writeDeg(float deg) {
  float us = SERVO_MIN_US + (SERVO_MAX_US - SERVO_MIN_US) * (deg / 180.0f);
  uint32_t duty = (uint32_t)(us / (1000000.0f / PWM_HZ) * ((1 << PWM_BITS) - 1) + 0.5f);
  ledcWrite(SERVO_PIN, duty);
}

void servoMove(float deg) {
  ServoLock lock;
  if (deg < SERVO_LIMIT_MIN_DEG) deg = SERVO_LIMIT_MIN_DEG;
  if (deg > SERVO_LIMIT_MAX_DEG) deg = SERVO_LIMIT_MAX_DEG;
  if (!s_attached) {
    // First command: the horn position is unknown, so start the pulses at the centre and ramp from there.
    s_attachOk = ledcAttach(SERVO_PIN, PWM_HZ, PWM_BITS);
    if (!s_attachOk) Serial.println("servo: ledcAttach failed, no pulses on the signal pin");
    s_pos = 90;
    writeDeg(s_pos);
    s_attached = true;
    s_lastTick = millis();
  }
  s_target = deg;
}

void servoSetSpeed(float degPerSec) {
  if (degPerSec < 5) degPerSec = 5;
  if (degPerSec > 360) degPerSec = 360;
  ServoLock lock;
  s_speed = degPerSec;
}

void servoOff() {
  ServoLock lock;
  if (!s_attached) return;
  ledcDetach(SERVO_PIN);
  pinMode(SERVO_PIN, INPUT);
  s_attached = false;
}

void servoUpdate() {
  ServoLock lock;
  if (!s_attached) return;
  uint32_t now = millis();
  float step = s_speed * (now - s_lastTick) / 1000.0f;
  s_lastTick = now;
  if (s_pos == s_target) return;
  if (fabsf(s_target - s_pos) <= step) {
    s_pos = s_target;
  } else {
    s_pos += s_target > s_pos ? step : -step;
  }
  writeDeg(s_pos);
}

bool servoActive() {
  ServoLock lock;
  return s_attached;
}
float servoPosition() {
  ServoLock lock;
  return s_pos;
}
float servoTarget() {
  ServoLock lock;
  return s_target;
}

void servoSnapshot(bool *active, float *pos, float *target) {
  ServoLock lock;
  *active = s_attached;
  *pos = s_pos;
  *target = s_target;
}

void servoSelfTest(Print &out) {
  bool wasActive = servoActive();
  float oldTarget = servoTarget();
  servoMove(90);
  delay(80);  // pulses at the centre, ramp finished (it starts there)
  const int pin = SERVO_PIN;
  uint32_t pulses = 0, periods = 0, highSamples = 0, samples = 0;
  int64_t sumHigh = 0, minHigh = INT64_MAX, maxHigh = 0, sumPeriod = 0, lastRise = -1, rise = -1;
  {
    ServoLock lock;  // the ramp in loop() waits for these 120 ms
    gpio_input_enable((gpio_num_t)pin);  // input buffer on, output routing untouched (gpio_set_direction would unplug the LEDC signal): reads the real pad level
    int last = gpio_get_level((gpio_num_t)pin);
    int64_t end = esp_timer_get_time() + 120000;
    for (int64_t now = esp_timer_get_time(); now < end; now = esp_timer_get_time()) {
      int lvl = gpio_get_level((gpio_num_t)pin);
      samples++;
      if (lvl) highSamples++;
      if (lvl && !last) {
        if (lastRise >= 0) {
          sumPeriod += now - lastRise;
          periods++;
        }
        lastRise = rise = now;
      } else if (!lvl && last && rise >= 0) {
        int64_t w = now - rise;
        sumHigh += w;
        pulses++;
        if (w < minHigh) minHigh = w;
        if (w > maxHigh) maxHigh = w;
      }
      last = lvl;
    }
  }
  float expected = SERVO_MIN_US + (SERVO_MAX_US - SERVO_MIN_US) * 0.5f;
  float avg = pulses ? (float)sumHigh / pulses : 0, period = periods ? (float)sumPeriod / periods : 0;
  const char *verdict;
  if (!s_attachOk) verdict = "the LEDC refused the pin: no pulses are generated (firmware or pin problem)";
  else if (pulses == 0 && highSamples == 0) verdict = "pin stuck LOW with the pulses running: short to GND, or something holds the line low (check the wire at D4 and the servo plug)";
  else if (pulses == 0 && highSamples == samples) verdict = "pin stuck HIGH: short to a supply or a driver fights the pin";
  else if (pulses == 0) verdict = "no clean pulses seen";
  else if (fabsf(avg - expected) <= 80 && fabsf(period - 20000) <= 600) verdict = "signal OK at the XIAO pin: if the servo still does not move, look at its power and polarity, the wire from D4 to the orange lead, or the servo itself";
  else verdict = "pulses present but the width or period is off (loaded line, or a time stolen by another task: run it again)";
  out.printf("{\"servo_test\":{\"attach_ok\":%s,\"expected_us\":%.0f,\"pulses\":%u,\"width_us_avg\":%.0f,\"width_us_min\":%lld,\"width_us_max\":%lld,\"period_us_avg\":%.0f,\"high_percent\":%.1f,\"verdict\":\"%s\"}}\n",
             s_attachOk ? "true" : "false", (double)expected, (unsigned)pulses, (double)avg, (long long)(pulses ? minHigh : 0), (long long)maxHigh, (double)period,
             samples ? 100.0 * highSamples / samples : 0.0, verdict);
  if (wasActive) servoMove(oldTarget);
  else servoOff();
}
