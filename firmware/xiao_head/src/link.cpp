#include "link.h"

#include <errno.h>
#include <fcntl.h>
#include <string.h>
#include <unistd.h>

#include "audio.h"
#include "lwip/sockets.h"

// Plain lwIP sockets instead of NetworkClient: its write() retries for up to 10 s on a full socket, and a dead PC must
// never hold up the face events or the audio tasks.

static const uint32_t REPLY_WAIT_MS = 300;    // a reply may wait this long for room in the socket before it is dropped
static const uint32_t EVENT_LOCK_MS = 20;     // an event waits at most this long for another writer to finish
static const uint32_t FINISH_LINE_MS = 500;   // a line that is half sent must be finished, or the client is dropped
static const int CMD_QUEUE_LEN = 8;

struct LinkCmd {
  uint32_t gen;  // control connection the command came from: no reply if that client has gone since
  bool preHandled;
  char line[LINK_LINE_MAX + 1];
};

static int s_listen[3] = {-1, -1, -1};  // control, mic, speaker
static volatile int s_ctlClient = -1;
static volatile bool s_ctlBroken = false;   // a writer saw an error; the control task closes the socket
static volatile uint32_t s_ctlGen = 0;
static volatile bool s_paused = false;
static volatile uint32_t s_eventsDropped = 0;
static SemaphoreHandle_t s_ctlMutex = nullptr;  // serialises writes to the control client (loop, player task, HTTP task)
static QueueHandle_t s_cmdQueue = nullptr;
static LinkCommandHandler s_handler = nullptr;
static TaskHandle_t s_ctlTask = nullptr;

// ---------------------------------------------------------------- socket helpers
static int openListener(uint16_t port) {
#if CONFIG_LWIP_IPV6
  // Dual stack, like esp_http_server and ArduinoOTA: lumi-head.local may resolve to an IPv6 address.
  int fd = socket(AF_INET6, SOCK_STREAM, IPPROTO_TCP);
  if (fd < 0) return -1;
  struct sockaddr_in6 addr = {};
  addr.sin6_family = AF_INET6;
  addr.sin6_port = htons(port);
  addr.sin6_addr = in6addr_any;
#else
  int fd = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
  if (fd < 0) return -1;
  struct sockaddr_in addr = {};
  addr.sin_family = AF_INET;
  addr.sin_port = htons(port);
  addr.sin_addr.s_addr = htonl(INADDR_ANY);
#endif
  int one = 1;
  setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &one, sizeof(one));
  if (bind(fd, (struct sockaddr *)&addr, sizeof(addr)) != 0 || listen(fd, 1) != 0) {
    close(fd);
    return -1;
  }
  fcntl(fd, F_SETFL, fcntl(fd, F_GETFL, 0) | O_NONBLOCK);
  return fd;
}

void linkCloseSocket(int &fd) {
  if (fd >= 0) {
    shutdown(fd, SHUT_RDWR);
    close(fd);
  }
  fd = -1;
}

bool linkAcceptReplacing(int listenFd, int &clientFd) {
  if (listenFd < 0) return false;
  fd_set rd;
  FD_ZERO(&rd);
  FD_SET(listenFd, &rd);
  struct timeval tv = {0, 0};
  if (select(listenFd + 1, &rd, nullptr, nullptr, &tv) <= 0 || !FD_ISSET(listenFd, &rd)) return false;
  // Close the old client before accepting: lwIP has 16 sockets in all and the two HTTP servers need theirs.
  linkCloseSocket(clientFd);
  int fd = accept(listenFd, nullptr, nullptr);
  if (fd < 0) return false;
  int one = 1;
  setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof(one));  // small lines and audio chunks: no Nagle delay
  setsockopt(fd, SOL_SOCKET, SO_KEEPALIVE, &one, sizeof(one));
  int idle = 5, intvl = 2, cnt = 3;  // a PC that vanished without closing is noticed after about 11 s
  setsockopt(fd, IPPROTO_TCP, TCP_KEEPIDLE, &idle, sizeof(idle));
  setsockopt(fd, IPPROTO_TCP, TCP_KEEPINTVL, &intvl, sizeof(intvl));
  setsockopt(fd, IPPROTO_TCP, TCP_KEEPCNT, &cnt, sizeof(cnt));
  clientFd = fd;
  return true;
}

int linkListenSocket(uint16_t port) {
  switch (port) {
    case LINK_PORT_CONTROL: return s_listen[0];
    case LINK_PORT_MIC: return s_listen[1];
    case LINK_PORT_SPK: return s_listen[2];
    default: return -1;
  }
}

// ---------------------------------------------------------------- writing to the control client
// Sends one whole line (with its "\n"). waitMs is how long to wait for room before the first byte; once part of a line
// is out it must be finished, otherwise the stream is corrupt and the client is dropped.
static bool sendLine(const char *buf, size_t len, uint32_t lockMs, uint32_t waitMs) {
  if (!s_ctlMutex || xSemaphoreTake(s_ctlMutex, pdMS_TO_TICKS(lockMs)) != pdTRUE) return false;
  int fd = s_ctlClient;
  bool ok = false;
  if (fd >= 0 && !s_ctlBroken) {
    size_t sent = 0;
    uint32_t start = millis();
    while (sent < len) {
      int n = send(fd, buf + sent, len - sent, MSG_DONTWAIT);
      if (n > 0) {
        sent += (size_t)n;
        continue;
      }
      if (n < 0 && errno != EAGAIN && errno != EWOULDBLOCK) {
        s_ctlBroken = true;
        break;
      }
      uint32_t waited = millis() - start;
      if (sent == 0 && waited >= waitMs) break;  // nothing sent yet: drop the line, the stream is still clean
      if (sent > 0 && waited >= FINISH_LINE_MS) {
        s_ctlBroken = true;
        break;
      }
      vTaskDelay(1);
    }
    ok = sent == len;
  }
  xSemaphoreGive(s_ctlMutex);
  return ok;
}

bool linkSendEvent(const char *text) {
  if (s_ctlClient < 0 || s_paused) return false;
  char line[LINK_LINE_MAX + 16];
  size_t len = strnlen(text, sizeof(line) - 2);
  memcpy(line, text, len);
  line[len++] = '\n';
  bool ok = sendLine(line, len, EVENT_LOCK_MS, 0);
  if (!ok) s_eventsDropped = s_eventsDropped + 1;
  return ok;
}

// Collects a command's whole output and sends it as exactly one line.
class ReplyPrint : public Print {
 public:
  size_t write(uint8_t c) override {
    if (_len < sizeof(_buf) - 2) _buf[_len++] = (char)c;
    return 1;
  }
  size_t write(const uint8_t *data, size_t size) override {
    for (size_t i = 0; i < size; i++) write(data[i]);
    return size;
  }
  void send(uint32_t gen) {
    while (_len > 0 && (_buf[_len - 1] == '\n' || _buf[_len - 1] == '\r' || _buf[_len - 1] == ' ')) _len--;
    if (_len == 0) return;  // nothing printed (empty line): no reply
    for (size_t i = 0; i < _len; i++) {
      if (_buf[i] == '\n' || _buf[i] == '\r') _buf[i] = ' ';  // one reply line, whatever the handler printed
    }
    if (_len >= 3 && memcmp(_buf, "EV ", 3) == 0) _buf[0] = '_';  // a reply never looks like an event
    _buf[_len++] = '\n';
    if (gen == s_ctlGen) sendLine(_buf, _len, REPLY_WAIT_MS, REPLY_WAIT_MS);
    _len = 0;
  }

 private:
  char _buf[1280];
  size_t _len = 0;
};

static ReplyPrint s_reply;  // only used from loop()

// ---------------------------------------------------------------- control task
static void closeControl() {
  xSemaphoreTake(s_ctlMutex, portMAX_DELAY);
  int fd = s_ctlClient;
  linkCloseSocket(fd);
  s_ctlClient = -1;
  s_ctlBroken = false;
  s_ctlGen = s_ctlGen + 1;  // replies still queued for this client are dropped
  xSemaphoreGive(s_ctlMutex);
}

static void sendImmediate(const char *text) {
  char line[64];
  int n = snprintf(line, sizeof(line), "%s\n", text);
  sendLine(line, (size_t)n, REPLY_WAIT_MS, REPLY_WAIT_MS);
}

static void dispatchLine(char *line, size_t len) {
  while (len > 0 && (line[len - 1] == '\r' || line[len - 1] == ' ' || line[len - 1] == '\t')) len--;
  line[len] = 0;
  char *p = line;
  while (*p == ' ' || *p == '\t') p++;
  if (*p == 0) return;
  LinkCmd cmd;
  cmd.gen = s_ctlGen;
  cmd.preHandled = false;
  if (strcmp(p, "spk stop") == 0) {
    audioSpeakerStop();  // barge-in at once; loop() only sends the reply, in order with the others
    cmd.preHandled = true;
  }
  strncpy(cmd.line, p, LINK_LINE_MAX);
  cmd.line[LINK_LINE_MAX] = 0;
  if (xQueueSend(s_cmdQueue, &cmd, 0) != pdTRUE) sendImmediate("ERR busy");
}

static void controlTask(void *) {
  char line[LINK_LINE_MAX + 1];
  size_t len = 0;
  bool overflow = false;
  uint8_t buf[128];
  for (;;) {
    if (s_paused) {
      if (s_ctlClient >= 0) closeControl();
      vTaskDelay(pdMS_TO_TICKS(20));
      continue;
    }
    if (s_ctlBroken) closeControl();

    int listenFd = s_listen[0];
    int fd = s_ctlClient;
    fd_set rd;
    FD_ZERO(&rd);
    FD_SET(listenFd, &rd);
    int maxFd = listenFd;
    if (fd >= 0) {
      FD_SET(fd, &rd);
      if (fd > maxFd) maxFd = fd;
    }
    struct timeval tv = {0, 50000};  // wake up now and then to notice s_ctlBroken and s_paused
    if (select(maxFd + 1, &rd, nullptr, nullptr, &tv) <= 0) continue;

    if (FD_ISSET(listenFd, &rd)) {
      xSemaphoreTake(s_ctlMutex, portMAX_DELAY);
      int client = s_ctlClient;
      bool fresh = linkAcceptReplacing(listenFd, client);
      if (fresh || client != s_ctlClient) {
        s_ctlClient = client;
        s_ctlBroken = false;
        s_ctlGen = s_ctlGen + 1;
      }
      xSemaphoreGive(s_ctlMutex);
      if (fresh) {
        len = 0;
        overflow = false;
        char hello[40];
        snprintf(hello, sizeof(hello), "EV HELLO lumi-link %d", LINK_VERSION);
        sendImmediate(hello);
      }
      continue;  // fd may have changed: select again
    }

    if (fd >= 0 && FD_ISSET(fd, &rd)) {
      int n = recv(fd, buf, sizeof(buf), MSG_DONTWAIT);
      if (n == 0 || (n < 0 && errno != EAGAIN && errno != EWOULDBLOCK)) {
        closeControl();
        len = 0;
        overflow = false;
        continue;
      }
      for (int i = 0; i < n; i++) {
        char c = (char)buf[i];
        if (c == '\n') {
          if (overflow) {
            sendImmediate("ERR line too long");
          } else {
            dispatchLine(line, len);
          }
          len = 0;
          overflow = false;
        } else if (len < LINK_LINE_MAX) {
          line[len++] = c;
        } else {
          overflow = true;
        }
      }
    }
  }
}

// ---------------------------------------------------------------- public
bool linkBegin(LinkCommandHandler handler) {
  s_handler = handler;
  if (!s_ctlMutex) s_ctlMutex = xSemaphoreCreateMutex();
  if (!s_cmdQueue) s_cmdQueue = xQueueCreate(CMD_QUEUE_LEN, sizeof(LinkCmd));
  const uint16_t ports[3] = {LINK_PORT_CONTROL, LINK_PORT_MIC, LINK_PORT_SPK};
  bool ok = true;
  for (int i = 0; i < 3; i++) {
    if (s_listen[i] < 0) s_listen[i] = openListener(ports[i]);
    ok = ok && s_listen[i] >= 0;
  }
  if (!s_ctlTask && s_listen[0] >= 0) {
    // Priority 3, either core: it only waits in select() and copies a few bytes.
    xTaskCreatePinnedToCore(controlTask, "link_ctl", 6144, nullptr, 3, &s_ctlTask, tskNO_AFFINITY);
  }
  return ok && s_ctlTask != nullptr && s_ctlMutex && s_cmdQueue;
}

void linkPoll() {
  if (!s_cmdQueue || !s_handler) return;
  LinkCmd cmd;
  // A few per call so that the servo ramp and the mouth sync in loop() keep running under a burst of commands.
  for (int i = 0; i < 4 && xQueueReceive(s_cmdQueue, &cmd, 0) == pdTRUE; i++) {
    if (cmd.gen != s_ctlGen) continue;  // its client has gone
    s_handler(String(cmd.line), s_reply, cmd.preHandled);
    s_reply.send(cmd.gen);
  }
}

void linkPause(bool pause) { s_paused = pause; }
bool linkPaused() { return s_paused; }
bool linkControlConnected() { return s_ctlClient >= 0; }
uint32_t linkEventsDropped() { return s_eventsDropped; }
