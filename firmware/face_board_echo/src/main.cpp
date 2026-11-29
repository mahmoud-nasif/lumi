// Face board (Waveshare ESP32-S3-Touch-LCD-2.1B): UART echo for the XIAO link test (T7).
//
// Wiring (docs/bench_wiring_2026-11-15.png): XIAO D6 (TX) -> this board RXD, XIAO D7 (RX) <- this board TXD, common GND.
// Pins per docs/HARDWARE.md (TXD = GPIO43, RXD = GPIO44, VERIFY against the Waveshare wiki).
//
// Protocol, one line per message, '\n' ends it:
//   any line      echoed back unchanged
//   #BAUD <n>     replies "#OK <n>", then switches to <n> baud. With no byte received for 5 s at a changed
//                 baud rate it falls back to 115200, so a failed switch cannot lock the link.
// USB serial (the "USB" port) prints a status line every 2 s while traffic arrives.
#include <Arduino.h>

static const int UART_RX_PIN = 44;  // face board RXD
static const int UART_TX_PIN = 43;  // face board TXD
static const uint32_t DEFAULT_BAUD = 115200;
static const uint32_t FALLBACK_MS = 5000;

static uint32_t s_baud = DEFAULT_BAUD;
static String s_line;
static bool s_overflow = false;
static uint32_t s_lines = 0, s_bytes = 0, s_dropped = 0, s_baudChanges = 0;
static uint32_t s_lastRxMs = 0, s_lastPrintMs = 0, s_lastPrintBytes = 0;

static void handleLine(const String &line) {
  if (line.startsWith("#BAUD ")) {
    uint32_t n = (uint32_t)line.substring(6).toInt();
    if (n >= 9600 && n <= 2000000) {
      Serial1.printf("#OK %u\n", (unsigned)n);
      Serial1.flush();
      delay(5);
      Serial1.updateBaudRate(n);
      s_baud = n;
      s_baudChanges++;
      Serial.printf("baud -> %u\n", (unsigned)n);
    } else {
      Serial1.print("#ERR baud\n");
    }
    return;
  }
  Serial1.print(line);
  Serial1.print('\n');
  s_lines++;
}

void setup() {
  Serial.begin(115200);
  // USB status text must never stall the echo loop: with no host reading, a full USB-CDC buffer would
  // otherwise block every Serial.print for the default timeout and the echoes would arrive late.
  Serial.setTxTimeoutMs(0);
  delay(1500);
  Serial.println();
  Serial.println("Face board UART echo (T7 test)");
  Serial.printf("UART1: RX GPIO%d, TX GPIO%d, %u baud\n", UART_RX_PIN, UART_TX_PIN, (unsigned)s_baud);
  Serial1.setRxBufferSize(2048);
  Serial1.begin(s_baud, SERIAL_8N1, UART_RX_PIN, UART_TX_PIN);
  s_lastRxMs = millis();
}

void loop() {
  while (Serial1.available()) {
    int c = Serial1.read();
    s_bytes++;
    s_lastRxMs = millis();
    if (c == '\n') {
      if (s_overflow) {
        s_dropped++;
      } else {
        handleLine(s_line);
      }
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

  uint32_t now = millis();
  if (s_baud != DEFAULT_BAUD && now - s_lastRxMs > FALLBACK_MS) {
    s_baud = DEFAULT_BAUD;
    Serial1.updateBaudRate(s_baud);
    s_line = "";
    s_overflow = false;
    s_lastRxMs = now;
    Serial.println("no traffic at the changed baud: back to 115200");
  }
  if (now - s_lastPrintMs >= 2000) {
    s_lastPrintMs = now;
    if (s_bytes != s_lastPrintBytes) {
      Serial.printf("link: %u lines echoed, %u bytes in, %u dropped (too long), baud %u, %u baud changes\n", (unsigned)s_lines, (unsigned)s_bytes,
                    (unsigned)s_dropped, (unsigned)s_baud, (unsigned)s_baudChanges);
      s_lastPrintBytes = s_bytes;
    }
  }
  delay(1);
}
