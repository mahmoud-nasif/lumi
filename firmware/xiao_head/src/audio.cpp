#include "audio.h"

#include <Arduino.h>
#include <ESP_I2S.h>
#include <errno.h>
#include <math.h>

#include "esp_heap_caps.h"
#include "link.h"
#include "lwip/sockets.h"

static const uint32_t RING_SIZE = 32768;  // power of two, 1.02 s of 16 kHz s16 mono
static const uint32_t RING_MASK = RING_SIZE - 1;
static const uint32_t BYTES_PER_MS = AUDIO_RATE * 2 / 1000;
static const uint32_t START_BYTES = 60 * BYTES_PER_MS;  // enough to ride out Wi-Fi jitter without a gap at the start
static const uint32_t STALL_START_MS = 50;      // a short clip below START_BYTES still plays once no more data comes
static const uint32_t END_GAP_MS = 150;         // ring empty this long = end of the utterance
static const uint32_t AMP_IDLE_MS = 2000;       // then the I2S clock stops and the MAX98357A mutes
static const uint32_t DISCARD_QUIET_MS = 100;   // after "spk stop": drop socket data until it has been quiet this long
static const uint32_t DISCARD_MAX_MS = 1000;    // ... but never longer than this
static const size_t BLOCK = 256;                // frames per I2S write, 16 ms; the DMA queue holds 90 ms more
static const uint32_t LEVEL_WINDOW = AUDIO_RATE * 60 / 1000;  // mouth level window, 960 samples
static const float MOUTH_DB_FLOOR = -50.0f;     // dBFS (RMS) that maps to a closed mouth
static const float MOUTH_DB_FULL = -15.0f;      // dBFS that maps to a fully open mouth

static I2SClass s_i2s;  // own port (I2S_NUM_AUTO): the PDM microphone keeps the other one
static uint8_t *s_ring = nullptr;
// Free-running byte counters. Only the player task changes them; other tasks only read them for the status.
static volatile uint32_t s_head = 0, s_tail = 0;
static int s_client = -1;  // speaker client socket, player task only
static volatile bool s_clientOn = false;
static volatile bool s_ampOn = false;
static volatile bool s_playing = false;
static volatile uint32_t s_playCount = 0;
static volatile uint32_t s_underruns = 0;
static volatile int s_level = 0;
static volatile int s_volume = AUDIO_DEFAULT_SPEECH_VOLUME;
static volatile bool s_stopReq = false;
static TaskHandle_t s_task = nullptr;

struct ToneReq {
  uint16_t hz, ms;
  uint8_t vol;
};
static SemaphoreHandle_t s_toneMutex = nullptr;  // one tone caller at a time (USB loop and the HTTP task may both ask)
static portMUX_TYPE s_toneMux = portMUX_INITIALIZER_UNLOCKED;
static ToneReq s_toneReq;
static uint32_t s_toneReqId = 0;   // written by audioTone, under s_toneMux
static uint32_t s_toneDoneId = 0;  // written by the player, under s_toneMux
static bool s_toneOk = false;

// ---------------------------------------------------------------- player task state (player task only)
enum PlayState { IDLE, PLAYING };

struct Player {
  PlayState state = IDLE;
  uint32_t idleSince = 0;
  uint32_t emptySince = 0;   // 0 = ring not empty
  bool rebuffering = false;  // ring ran dry during playback: wait for START_BYTES again
  uint32_t lastData = 0;
  bool discarding = false;
  bool endAfterDiscard = false;
  uint32_t discardStart = 0, discardLast = 0;
  // tone
  bool toneOn = false;
  uint32_t toneTaken = 0;  // id of the last request taken
  size_t toneTotal = 0, toneDone = 0, toneFade = 0;
  float tonePhase = 0, toneStep = 0, toneAmp = 0;
  // mouth level
  float sumSq = 0;
  uint32_t levelCount = 0;
};

static bool ampStart() {
  if (s_ampOn) return true;
  s_i2s.setPins(AUDIO_BCLK_PIN, AUDIO_LRC_PIN, AUDIO_DIN_PIN);
  if (!s_i2s.begin(I2S_MODE_STD, AUDIO_RATE, I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_STEREO)) {
    s_i2s.end();
    return false;
  }
  s_i2s.setTimeout(100);  // a write never waits longer than this, even if the DMA stalled
  s_ampOn = true;
  return true;
}

// Stopping the clock mutes the amp at once (no BCLK), which is also the fastest way to silence for "spk stop".
static void ampStop() {
  if (!s_ampOn) return;
  s_i2s.end();
  s_ampOn = false;
}

static void finishTone(Player &p, bool ok) {
  portENTER_CRITICAL(&s_toneMux);
  s_toneOk = ok;
  s_toneDoneId = p.toneTaken;
  portEXIT_CRITICAL(&s_toneMux);
  p.toneOn = false;
}

static void takeTone(Player &p) {
  ToneReq req;
  bool fresh = false;
  portENTER_CRITICAL(&s_toneMux);
  if (s_toneReqId != p.toneTaken) {
    req = s_toneReq;
    p.toneTaken = s_toneReqId;
    fresh = true;
  }
  portEXIT_CRITICAL(&s_toneMux);
  if (!fresh) return;
  p.toneOn = true;
  p.toneTotal = (size_t)AUDIO_RATE * req.ms / 1000;
  p.toneDone = 0;
  p.toneFade = AUDIO_RATE / 100;  // 10 ms
  p.tonePhase = 0;
  p.toneStep = 2.0f * (float)M_PI * req.hz / AUDIO_RATE;
  p.toneAmp = 32767.0f * req.vol / 100.0f;
}

static void flushRing() {
  // Keep a trailing half sample: it belongs to the next sample from the socket, and dropping it would shift them all.
  s_tail = s_tail + ((s_head - s_tail) & ~1u);
}

static void serviceSocket(Player &p, uint32_t now) {
  if (linkAcceptReplacing(linkListenSocket(LINK_PORT_SPK), s_client)) {
    if ((s_head - s_tail) & 1) s_head = s_head - 1;  // half sample left by the old client
  }
  s_clientOn = s_client >= 0;
  if (s_client < 0) return;
  // Read only while the ring has room: a full ring leaves the data in the TCP window, which paces the PC.
  for (int i = 0; i < 8; i++) {
    uint32_t space = RING_SIZE - (s_head - s_tail);
    if (space == 0) break;
    uint32_t pos = s_head & RING_MASK;
    uint32_t len = RING_SIZE - pos < space ? RING_SIZE - pos : space;
    int n = recv(s_client, s_ring + pos, len, MSG_DONTWAIT);
    if (n > 0) {
      s_head = s_head + (uint32_t)n;
      p.lastData = now;
      if (p.discarding) {
        flushRing();
        p.discardLast = now;
      }
      continue;
    }
    if (n == 0 || (errno != EAGAIN && errno != EWOULDBLOCK)) {
      linkCloseSocket(s_client);  // closed by the PC: what is buffered still plays
      s_clientOn = false;
    }
    break;
  }
}

static void endPlayback(Player &p, uint32_t now) {
  p.state = IDLE;
  p.idleSince = now;
  p.rebuffering = false;
  p.emptySince = 0;
  s_playing = false;
  s_level = 0;
}

static bool readyToStart(const Player &p, uint32_t buffered, uint32_t now) {
  if (buffered >= START_BYTES) return true;
  return buffered >= 2 && (s_client < 0 || now - p.lastData >= STALL_START_MS);
}

static void publishLevel(Player &p) {
  float rms = sqrtf(p.sumSq / p.levelCount);
  float db = 20.0f * log10f(rms / 32768.0f + 1e-6f);
  int lvl = (int)((db - MOUTH_DB_FLOOR) * 100.0f / (MOUTH_DB_FULL - MOUTH_DB_FLOOR) + 0.5f);
  s_level = lvl < 0 ? 0 : (lvl > 100 ? 100 : lvl);
  p.sumSq = 0;
  p.levelCount = 0;
}

// Mix one block of speech (scaled by vol) and tone into out and send it to the amp. Blocks while the DMA queue is full,
// which is what paces this task.
static void playBlock(Player &p, size_t speech, size_t frames) {
  static int16_t out[BLOCK * 2];
  const int32_t gain = (int32_t)s_volume * AUDIO_MAX_VOLUME * 32768 / 10000;  // Q15; vol 100 = AUDIO_MAX_VOLUME % of full scale
  const int32_t cap = 32767 * AUDIO_MAX_VOLUME / 100;                           // hard limit for speech and tone together
  uint32_t t = s_tail;
  for (size_t i = 0; i < frames; i++) {
    int32_t raw = 0, s = 0;
    if (i < speech) {
      int16_t v = (int16_t)(s_ring[t & RING_MASK] | (s_ring[(t + 1) & RING_MASK] << 8));
      t += 2;
      raw = v;
      s = (v * gain) >> 15;
    }
    if (p.toneOn && p.toneDone < p.toneTotal) {
      size_t k = p.toneDone++;
      float env = 1.0f;
      if (k < p.toneFade) env = (float)k / p.toneFade;
      else if (p.toneTotal - k < p.toneFade) env = (float)(p.toneTotal - k) / p.toneFade;
      int32_t tone = (int32_t)(sinf(p.tonePhase) * p.toneAmp * env);
      p.tonePhase += p.toneStep;
      if (p.tonePhase > 2.0f * (float)M_PI) p.tonePhase -= 2.0f * (float)M_PI;
      raw += tone;
      s += tone;
    }
    if (s > cap) s = cap;
    if (s < -cap) s = -cap;
    out[2 * i] = (int16_t)s;
    out[2 * i + 1] = (int16_t)s;
    p.sumSq += (float)raw * (float)raw;
    if (++p.levelCount >= LEVEL_WINDOW) publishLevel(p);
  }
  s_tail = t;
  if (p.toneOn && p.toneDone >= p.toneTotal) finishTone(p, true);
  s_i2s.write((uint8_t *)out, frames * 4);
}

static void playerTask(void *) {
  Player p;
  p.idleSince = millis();
  for (;;) {
    uint32_t now = millis();

    if (linkPaused()) {  // OTA update: drop everything and keep the amp off
      linkCloseSocket(s_client);
      s_clientOn = false;
      flushRing();
      if (p.toneOn) finishTone(p, false);
      takeTone(p);
      if (p.toneOn) finishTone(p, false);
      endPlayback(p, now);
      p.discarding = false;
      p.endAfterDiscard = false;
      ampStop();
      vTaskDelay(pdMS_TO_TICKS(20));
      continue;
    }

    serviceSocket(p, now);

    if (s_stopReq) {
      s_stopReq = false;
      bool had = p.state == PLAYING || (s_head - s_tail) >= 2 || p.toneOn;
      if (had) {
        ampStop();
        flushRing();
        if (p.toneOn) finishTone(p, true);
        if (p.state == PLAYING) p.endAfterDiscard = true;
        endPlayback(p, now);
        p.discarding = true;
        p.discardStart = p.discardLast = now;
      }
    }

    if (p.discarding) {
      if (now - p.discardLast >= DISCARD_QUIET_MS || now - p.discardStart >= DISCARD_MAX_MS) {
        p.discarding = false;
        flushRing();
        // EV SPK END only now: from here on, new audio on 8102 is played again.
        if (p.endAfterDiscard) linkSendEvent("EV SPK END");
        p.endAfterDiscard = false;
      } else {
        ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(5));
        continue;
      }
    }

    if (!p.toneOn) takeTone(p);
    uint32_t buffered = s_head - s_tail;

    if (p.state == IDLE) {
      if (!p.toneOn && !readyToStart(p, buffered, now)) {
        if (s_ampOn && now - p.idleSince >= AMP_IDLE_MS) ampStop();
        ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(s_client >= 0 ? 5 : 20));
        continue;
      }
      if (!ampStart()) {  // no I2S driver: throw the audio away rather than buffer it forever
        flushRing();
        if (p.toneOn) finishTone(p, false);
        vTaskDelay(pdMS_TO_TICKS(100));
        continue;
      }
      p.state = PLAYING;
      p.rebuffering = false;
      p.emptySince = 0;
      p.sumSq = 0;
      p.levelCount = 0;
      s_playing = true;
      s_playCount = s_playCount + 1;
      linkSendEvent("EV SPK START");
    }

    // PLAYING
    if (p.rebuffering && readyToStart(p, buffered, now)) {
      p.rebuffering = false;
      s_underruns = s_underruns + 1;  // data came back before the end gap: that was a gap in the middle
    }
    size_t speech = p.rebuffering ? 0 : buffered / 2;
    if (speech > BLOCK) speech = BLOCK;
    size_t frames = speech;
    if (p.toneOn) {
      size_t left = p.toneTotal - p.toneDone;
      if (left > BLOCK) left = BLOCK;
      if (left > frames) frames = left;
    }
    if (frames == 0) {
      p.rebuffering = true;  // ran dry: play again only from START_BYTES (or a stalled sender), so a gap is one gap, not crackle
      if (buffered >= 2) {   // refilling: not empty, so this is no end
        p.emptySince = 0;
        ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(2));
        continue;
      }
      if (p.emptySince == 0) p.emptySince = now ? now : 1;
      if (now - p.emptySince >= END_GAP_MS) {
        endPlayback(p, now);
        linkSendEvent("EV SPK END");
      } else {
        ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(2));
      }
      continue;
    }
    p.emptySince = 0;
    playBlock(p, speech, frames);
  }
}

// ---------------------------------------------------------------- public
bool audioBegin() {
  if (s_task) return true;
  s_ring = (uint8_t *)heap_caps_malloc(RING_SIZE, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
  if (!s_ring) s_ring = (uint8_t *)malloc(RING_SIZE);
  if (!s_ring) return false;
  s_toneMutex = xSemaphoreCreateMutex();
  if (!s_toneMutex) return false;
  // Priority 6 on core 1: above loop() (1), the HTTP servers (5) and the mic task (5), so the amp never runs dry while
  // the camera stream is busy. It blocks in the I2S write (DMA paced) or sleeps, so it never hogs the core.
  return xTaskCreatePinnedToCore(playerTask, "spk_player", 6144, nullptr, 6, &s_task, 1) == pdPASS;
}

bool audioTone(uint16_t freq_hz, uint16_t ms, uint8_t volume_percent) {
  if (freq_hz < 100 || freq_hz > 4000 || ms < 50 || ms > AUDIO_MAX_MS || volume_percent < 1 || volume_percent > AUDIO_MAX_VOLUME) return false;
  if (!s_task) return false;
  if (xSemaphoreTake(s_toneMutex, pdMS_TO_TICKS(AUDIO_MAX_MS + 2500)) != pdTRUE) return false;
  portENTER_CRITICAL(&s_toneMux);
  s_toneReq = {freq_hz, ms, volume_percent};
  uint32_t id = ++s_toneReqId;
  portEXIT_CRITICAL(&s_toneMux);
  xTaskNotifyGive(s_task);
  // Up to 1 s of a "spk stop" discard can come first, then the tone itself.
  uint32_t start = millis();
  bool done = false, ok = false;
  while (!done && millis() - start < (uint32_t)ms + 2500) {
    delay(5);
    portENTER_CRITICAL(&s_toneMux);
    done = s_toneDoneId == id;
    ok = s_toneOk;
    portEXIT_CRITICAL(&s_toneMux);
  }
  xSemaphoreGive(s_toneMutex);
  return done && ok;
}

void audioSetVolume(int percent) { s_volume = percent < 0 ? 0 : (percent > 100 ? 100 : percent); }
int audioVolume() { return s_volume; }

void audioSpeakerStop() {
  s_stopReq = true;
  if (s_task) xTaskNotifyGive(s_task);
}

bool audioPlaying() { return s_playing; }
uint32_t audioPlayCount() { return s_playCount; }
int audioMouthLevel() { return s_level; }
uint32_t audioUnderruns() { return s_underruns; }
uint32_t audioBufferedMs() { return ((s_head - s_tail) / 2) * 1000 / AUDIO_RATE; }
bool audioSpeakerConnected() { return s_clientOn; }
bool audioAmpOn() { return s_ampOn; }

size_t audioStateJson(char *out, size_t outSize) {
  int n = snprintf(out, outSize, "{\"playing\":%s,\"buffered_ms\":%u,\"underruns\":%u,\"volume\":%d,\"client\":%s,\"amp_on\":%s}",
                   s_playing ? "true" : "false", (unsigned)audioBufferedMs(), (unsigned)s_underruns, (int)s_volume,
                   s_clientOn ? "true" : "false", s_ampOn ? "true" : "false");
  return n < 0 ? 0 : (size_t)n;
}
