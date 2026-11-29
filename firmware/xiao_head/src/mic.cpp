#include "mic.h"

#include <Arduino.h>
#include <ESP_I2S.h>
#include <errno.h>
#include <math.h>

#include "link.h"
#include "lwip/sockets.h"

static const int MIC_CLK_PIN = 42;
static const int MIC_DATA_PIN = 41;

static I2SClass s_i2s;
static bool s_ok = false;

bool micBegin() {
  s_i2s.setPinsPdmRx(MIC_CLK_PIN, MIC_DATA_PIN);
  s_ok = s_i2s.begin(I2S_MODE_PDM_RX, MIC_SAMPLE_RATE, I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_MONO);
  if (s_ok) micDiscard(100);
  return s_ok;
}

bool micReady() { return s_ok; }

size_t micRead(uint8_t *buf, size_t len) {
  if (!s_ok) return 0;
  return s_i2s.readBytes((char *)buf, len);
}

void micDiscard(uint32_t ms) {
  uint8_t buf[512];
  size_t left = (size_t)MIC_SAMPLE_RATE * 2 * ms / 1000;
  while (left > 0) {
    size_t n = micRead(buf, left < sizeof(buf) ? left : sizeof(buf));
    if (n == 0) return;
    left -= n;
  }
}

bool micLevel(uint32_t ms, float *rms, int *peak, float *dc) {
  if (!s_ok) return false;
  int16_t buf[256];
  size_t want = (size_t)MIC_SAMPLE_RATE * ms / 1000;  // samples
  double sum = 0, sumSq = 0;
  int pk = 0;
  size_t got = 0;
  while (got < want) {
    size_t n = want - got < 256 ? want - got : 256;
    size_t bytes = micRead((uint8_t *)buf, n * 2);
    if (bytes == 0) break;
    n = bytes / 2;
    for (size_t i = 0; i < n; i++) {
      sum += buf[i];
      sumSq += (double)buf[i] * buf[i];
      int a = abs((int)buf[i]);
      if (a > pk) pk = a;
    }
    got += n;
  }
  if (got == 0) return false;
  double mean = sum / got;
  *dc = (float)mean;
  *rms = (float)sqrt(sumSq / got - mean * mean);  // AC part only: the DC offset is not sound
  *peak = pk;
  return true;
}

// ---------------------------------------------------------------- one reader at a time
static SemaphoreHandle_t micMutex() {
  static SemaphoreHandle_t m = xSemaphoreCreateMutex();  // thread-safe local static: made on first use
  return m;
}

bool micAcquire() { return xSemaphoreTake(micMutex(), 0) == pdTRUE; }
void micRelease() { xSemaphoreGive(micMutex()); }

// ---------------------------------------------------------------- Wi-Fi stream on TCP 8101
static const size_t CHUNK_BYTES = MIC_SAMPLE_RATE * 2 * 32 / 1000;  // 1024 bytes = 32 ms, the most sent in one piece
static const uint32_t FIFO_SIZE = 8192;                             // 256 ms of slack for Wi-Fi hiccups; power of two
static const uint32_t FIFO_MASK = FIFO_SIZE - 1;

static uint8_t s_fifo[FIFO_SIZE];
static TaskHandle_t s_streamTask = nullptr;
static volatile bool s_streamConnected = false;
static volatile uint32_t s_chunksSent = 0;
static volatile uint32_t s_chunksDropped = 0;

static void micStreamTask(void *) {
  int client = -1;
  bool own = false;  // this task holds the mic
  uint32_t head = 0, tail = 0;
  uint8_t chunk[CHUNK_BYTES];
  uint8_t junk[64];
  for (;;) {
    if (linkPaused()) {  // OTA update
      linkCloseSocket(client);
      s_streamConnected = false;
      if (own) micRelease();
      own = false;
      vTaskDelay(pdMS_TO_TICKS(20));
      continue;
    }
    if (linkAcceptReplacing(linkListenSocket(LINK_PORT_MIC), client)) head = tail = 0;
    s_streamConnected = client >= 0;
    if (client < 0) {
      if (own) micRelease();  // USB rec / level may use the mic again
      own = false;
      vTaskDelay(pdMS_TO_TICKS(20));
      continue;
    }
    // The PC is not meant to send anything here; reading notices a closed connection.
    int r = recv(client, junk, sizeof(junk), MSG_DONTWAIT);
    if (r == 0 || (r < 0 && errno != EAGAIN && errno != EWOULDBLOCK)) {
      linkCloseSocket(client);
      continue;
    }
    if (!own) {
      own = micAcquire();  // a USB rec may still be running: wait for it
      if (!own) {
        vTaskDelay(pdMS_TO_TICKS(20));
        continue;
      }
      head = tail = 0;
    }

    size_t n = micRead(chunk, CHUNK_BYTES) & ~(size_t)1;  // blocks for about 32 ms: this paces the task
    if (n == 0) {
      vTaskDelay(pdMS_TO_TICKS(10));
      continue;
    }
    if (FIFO_SIZE - (head - tail) >= n) {
      for (size_t i = 0; i < n; i++) s_fifo[(head + i) & FIFO_MASK] = chunk[i];
      head += n;
      s_chunksSent = s_chunksSent + 1;
    } else {
      s_chunksDropped = s_chunksDropped + 1;  // a slow client loses whole chunks; the mic reader never waits
    }
    while (head != tail) {
      uint32_t pos = tail & FIFO_MASK;
      uint32_t len = head - tail;
      if (len > FIFO_SIZE - pos) len = FIFO_SIZE - pos;
      if (len > CHUNK_BYTES) len = CHUNK_BYTES;
      int w = send(client, s_fifo + pos, len, MSG_DONTWAIT);
      if (w > 0) {
        tail += (uint32_t)w;
        continue;
      }
      if (w < 0 && errno != EAGAIN && errno != EWOULDBLOCK) linkCloseSocket(client);
      break;
    }
  }
}

bool micStreamBegin() {
  if (s_streamTask) return true;
  if (!s_ok || linkListenSocket(LINK_PORT_MIC) < 0) return false;
  // Priority 5 on core 1, next to the player (6) and above loop() (1). It sleeps in the I2S read most of the time.
  return xTaskCreatePinnedToCore(micStreamTask, "mic_stream", 6144, nullptr, 5, &s_streamTask, 1) == pdPASS;
}

bool micStreamConnected() { return s_streamConnected; }
uint32_t micChunksSent() { return s_chunksSent; }
uint32_t micChunksDropped() { return s_chunksDropped; }
