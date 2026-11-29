#include "uartlink.h"

#include "link.h"

static const uint32_t DEFAULT_BAUD = 115200;
static const uint32_t REPLY_TIMEOUT_MS = 200;

static uint32_t s_baud = DEFAULT_BAUD;
static bool s_started = false;
static SemaphoreHandle_t s_mutex = nullptr;  // Serial1 is used by loop(), the USB commands and the HTTP task
static String s_pollLine;
static volatile uint32_t s_events = 0;
static String s_lastEvent;

void uartLinkBegin() {
  if (!s_mutex) s_mutex = xSemaphoreCreateMutex();
  if (!s_started) {
    Serial1.setRxBufferSize(2048);
    Serial1.begin(s_baud, SERIAL_8N1, D7, D6);  // RX = D7, TX = D6
    s_started = true;
  }
}

static bool lockLink(uint32_t ms) { return xSemaphoreTake(s_mutex, pdMS_TO_TICKS(ms)) == pdTRUE; }
static void unlockLink() { xSemaphoreGive(s_mutex); }

static void drain() {
  delay(20);
  while (Serial1.available()) Serial1.read();
}

// One line from the face board, without the line end. false on timeout.
static bool readLine(String &out, uint32_t timeoutMs) {
  out = "";
  uint32_t start = millis();
  while (millis() - start < timeoutMs) {
    while (Serial1.available()) {
      char c = (char)Serial1.read();
      if (c == '\n') return true;
      if (c != '\r' && out.length() < 120) out += c;
    }
    delay(1);
  }
  return false;
}

static void noteEvent(const String &line) {
  s_events = s_events + 1;
  s_lastEvent = line;
  // Never block here: with nobody reading USB the write would stall while the link lock is held and starve the Wi-Fi /face command.
  if (Serial.availableForWrite() >= (int)line.length() + 8) {
    Serial.print("FACE ");
    Serial.println(line);
  }
  // Wi-Fi control client (src/link.h): "EV TAP 240 200 1" -> "EV FACE TAP 240 200 1". Non-blocking, dropped if the client is slow.
  String ev = "EV FACE " + line.substring(3);
  linkSendEvent(ev.c_str());
}

// ---------------------------------------------------------------- face commands and events
bool uartLinkSend(const String &cmd, String &reply, uint32_t timeoutMs) {
  if (!s_started) uartLinkBegin();
  if (!lockLink(500)) {
    reply = "busy";
    return false;
  }
  // events already waiting are reported, not mistaken for the reply
  String line;
  while (Serial1.available()) {
    char c = (char)Serial1.read();
    if (c == '\n') {
      if (line.startsWith("EV ")) noteEvent(line);
      line = "";
    } else if (c != '\r' && line.length() < 120) {
      line += c;
    }
  }
  Serial1.print(cmd);
  Serial1.print('\n');
  uint32_t start = millis();
  bool got = false;
  while (millis() - start < timeoutMs) {
    if (!readLine(line, timeoutMs - (millis() - start))) break;
    if (line.startsWith("EV ")) {
      noteEvent(line);
      continue;
    }
    reply = line;
    got = true;
    break;
  }
  if (!got) reply = "no reply from the face board (check the UART wires and that firmware/face_board is running)";
  unlockLink();
  return got;
}

void uartLinkPoll() {
  if (!s_started || !lockLink(0)) return;
  while (Serial1.available()) {
    char c = (char)Serial1.read();
    if (c == '\n') {
      if (s_pollLine.startsWith("EV ")) noteEvent(s_pollLine);
      s_pollLine = "";
    } else if (c != '\r' && s_pollLine.length() < 120) {
      s_pollLine += c;
    }
  }
  unlockLink();
}

static void faceCommand(const String &cmd, Print &out) {
  if (cmd.length() == 0) {
    out.printf("{\"face_events\":%u,\"last_event\":\"%s\"}\n", (unsigned)s_events, s_lastEvent.c_str());
    return;
  }
  String reply;
  bool ok = uartLinkSend(cmd, reply);
  reply.replace("\"", "'");  // keep the JSON valid
  out.printf("{\"face\":\"%s\",\"ok\":%s,\"reply\":\"%s\"}\n", cmd.c_str(), ok ? "true" : "false", reply.c_str());
}

// ---------------------------------------------------------------- T7 link test
static void ping(long count, long len, Print &out) {
  if (count < 1 || count > 20000) {
    out.println("ERR uart ping needs a count of 1..20000");
    return;
  }
  if (len < 4) len = 4;
  if (len > 48) len = 48;
  drain();

  uint32_t ok = 0, timeouts = 0, mismatches = 0;
  uint64_t rttSum = 0;
  uint32_t rttMax = 0;
  String reply;
  for (long i = 0; i < count; i++) {
    char head[16];
    snprintf(head, sizeof(head), "P%06ld:", i);
    String line = head;
    while ((long)line.length() < len) line += (char)('A' + (line.length() % 26));

    uint32_t t0 = micros();
    Serial1.print(line);
    Serial1.print('\n');
    if (!readLine(reply, REPLY_TIMEOUT_MS)) {
      timeouts++;
      drain();
      continue;
    }
    uint32_t rtt = micros() - t0;
    if (reply == line) {
      ok++;
      rttSum += rtt;
      if (rtt > rttMax) rttMax = rtt;
    } else {
      mismatches++;
      drain();
    }
    if ((i & 63) == 0) yield();
  }
  // One reply line (the Wi-Fi control port promises that), so the hint is a JSON field rather than a second line.
  out.printf("{\"uart_ping\":{\"baud\":%u,\"sent\":%ld,\"ok\":%u,\"timeout\":%u,\"mismatch\":%u,\"rtt_avg_us\":%u,\"rtt_max_us\":%u,\"pass\":%s}%s}\n",
             (unsigned)s_baud, count, (unsigned)ok, (unsigned)timeouts, (unsigned)mismatches, (unsigned)(ok ? rttSum / ok : 0), (unsigned)rttMax,
             ok == (uint32_t)count ? "true" : "false",
             ok == 0 ? ",\"hint\":\"no echo at all: check XIAO D6 -> face RXD and D7 <- face TXD (not swapped), common GND, and that the face board "
                       "runs firmware/face_board (or face_board_echo).\""
                     : "");
}

static void setBaud(long baud, Print &out) {
  if (baud < 9600 || baud > 2000000) {
    out.println("ERR uart baud needs 9600..2000000");
    return;
  }
  drain();
  Serial1.printf("#BAUD %ld\n", baud);
  String reply;
  if (!readLine(reply, 400) || reply != String("#OK ") + baud) {
    out.printf("ERR no #OK from the face board at %u baud (got \"%s\"); baud unchanged\n", (unsigned)s_baud, reply.c_str());
    return;
  }
  Serial1.flush();
  Serial1.updateBaudRate((uint32_t)baud);
  s_baud = (uint32_t)baud;
  drain();
  out.printf("OK uart baud %u\n", (unsigned)s_baud);
}

void uartLinkCommand(const String &argsIn, Print &out) {
  if (!s_started) uartLinkBegin();
  String args = argsIn;
  args.trim();
  if (args == "face" || args.startsWith("face ")) {
    String cmd = args.length() > 4 ? args.substring(5) : "";
    cmd.trim();
    faceCommand(cmd, out);
    return;
  }
  if (!lockLink(2000)) {
    out.println("ERR uart link busy");
    return;
  }
  if (args.startsWith("ping")) {
    String rest = args.substring(4);
    rest.trim();
    long count = rest.length() ? rest.toInt() : 100;
    int sp = rest.indexOf(' ');
    long len = sp > 0 ? rest.substring(sp + 1).toInt() : 16;
    ping(count, len, out);
  } else if (args.startsWith("baud ")) {
    setBaud(args.substring(5).toInt(), out);
  } else if (args.length() == 0) {
    out.printf("{\"uart_started\":%s,\"uart_baud\":%u,\"face_events\":%u}\n", s_started ? "true" : "false", (unsigned)s_baud, (unsigned)s_events);
  } else {
    out.println("ERR uart: ping <count> [len] | baud <n> | face <command>");
  }
  unlockLink();
}

// ---------------------------------------------------------------- raw transfer (face board update)
bool uartLinkTransferBegin(uint32_t wantBaud, uint32_t *baudOut) {
  if (!s_started) uartLinkBegin();
  if (!lockLink(2000)) return false;
  drain();
  Serial1.printf("#BAUD %u\n", (unsigned)wantBaud);
  String reply;
  if (readLine(reply, 400) && reply == String("#OK ") + wantBaud) {
    Serial1.flush();
    Serial1.updateBaudRate(wantBaud);
    s_baud = wantBaud;
    drain();
  }
  if (baudOut) *baudOut = s_baud;
  return true;
}

void uartLinkTransferWrite(const uint8_t *data, size_t len) { Serial1.write(data, len); }

bool uartLinkTransferReadLine(String &out, uint32_t timeoutMs) {
  uint32_t start = millis();
  while (millis() - start < timeoutMs) {
    if (!readLine(out, timeoutMs - (millis() - start))) return false;
    if (!out.startsWith("EV ") && out.length() > 0) return true;
  }
  return false;
}

void uartLinkTransferEnd() {
  if (s_baud != DEFAULT_BAUD) {
    // The face board is either still in the old speed (update failed: ask it to go back) or restarted at 115200 (update done).
    Serial1.printf("#BAUD %u\n", (unsigned)DEFAULT_BAUD);
    Serial1.flush();
    delay(30);
    Serial1.updateBaudRate(DEFAULT_BAUD);  // after 5 s without traffic the face board falls back by itself in the first case
    s_baud = DEFAULT_BAUD;
  }
  drain();
  unlockLink();
}
