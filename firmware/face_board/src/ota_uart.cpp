#include "ota_uart.h"

#include <Update.h>

#include "lumi_ota_proto.h"
#include "vendor/Display_ST7701.h"

namespace {

// Time spent in the flash driver, so the update speed can be explained (reported in the "#D" line and on USB).
uint32_t s_writeUs = 0, s_writeMaxUs = 0, s_endUs = 0, s_startMs = 0, s_frames = 0;
volatile uint32_t s_errOvf = 0, s_errFrame = 0, s_errOther = 0;  // UART receive errors during the update: lost or damaged bytes

class UpdateSink : public lumiota::Sink {
 public:
  bool begin(size_t size, const char *md5Hex) override {
    s_writeUs = s_writeMaxUs = s_endUs = s_frames = 0;
    s_errOvf = s_errFrame = s_errOther = 0;
    if (!Update.begin(size, U_FLASH)) return false;  // also fails when the image does not fit the other app slot
    Update.setMD5(md5Hex);
    return true;
  }
  bool write(const uint8_t *data, size_t len) override {
    uint32_t t0 = micros();
    bool ok = Update.write(const_cast<uint8_t *>(data), len) == len;
    uint32_t dt = micros() - t0;
    s_writeUs += dt;
    if (dt > s_writeMaxUs) s_writeMaxUs = dt;
    s_frames++;
    return ok;
  }
  bool end() override {
    uint32_t t0 = micros();
    bool ok = Update.end(false);  // false: not all bytes there, or the MD5 does not match
    s_endUs = micros() - t0;
    return ok;
  }
  void abort() override { Update.abort(); }
};

UpdateSink s_sink;
lumiota::Session s_session(s_sink);
volatile bool s_busy = false;

void sendLine(const String &s) {
  Serial1.print(s);
  Serial1.print('\n');
}

// While the update runs, flash writes stall the panel's PSRAM scan and the picture glitches (shifted, lagging). A dark panel hides that.
void panelOff() { Set_Backlight(0); }
void panelOn() { Set_Backlight(LCD_Backlight); }

// The update is over and this board keeps running: put the panel back. If flash was written, the panel may be out of step with its
// frame buffer, so restart (a restart takes about 3 s and also gives a clean state).
void resumeAfterFailure(const char *why) {
  bool touched = s_session.received() > 0;
  s_busy = false;
  Serial.printf("OTA: %s (naks %u, gaps %u, uart ovf %u frame %u other %u); %s\n", why, (unsigned)s_session.naks(), (unsigned)s_session.gaps(), (unsigned)s_errOvf, (unsigned)s_errFrame, (unsigned)s_errOther, touched ? "restarting to get a clean panel" : "the running firmware carries on");
  if (touched) {
    Serial1.flush();
    delay(150);
    ESP.restart();
  }
  panelOn();
}

void finish(lumiota::Session::Reply r) {
  switch (r) {
    case lumiota::Session::ACK:
      sendLine(String("#A ") + s_session.replySeq());
      break;
    case lumiota::Session::NAK:
      sendLine(String("#N ") + s_session.replySeq());
      break;
    case lumiota::Session::DONE: {
      String stats = String("wr=") + (s_writeUs / 1000) + " max=" + (s_writeMaxUs / 1000) + " end=" + (s_endUs / 1000) + " naks=" + s_session.naks() + " gaps=" + s_session.gaps() +
                     " ovf=" + s_errOvf + " frm=" + s_errFrame + " other=" + s_errOther;
      sendLine(String("#D ") + stats);
      Serial1.flush();
      Serial.printf("OTA: image stored and checked in %u ms (%s, %u frames), restarting\n", (unsigned)(millis() - s_startMs), stats.c_str(), (unsigned)s_frames);
      delay(150);
      ESP.restart();
      break;
    }
    case lumiota::Session::FAIL:
      sendLine(String("#F ") + Update.errorString());
      resumeAfterFailure(Update.errorString());
      break;
    default:
      break;
  }
}

}  // namespace

bool otaUartActive() { return s_busy; }

void otaUartLine(const String &line) {
  if (line.startsWith("OTA BEGIN ")) {
    String rest = line.substring(10);
    int sp = rest.indexOf(' ');
    long size = sp > 0 ? rest.substring(0, sp).toInt() : 0;
    String md5 = sp > 0 ? rest.substring(sp + 1) : "";
    md5.trim();
    md5.toLowerCase();
    if (size < 100000 || size > 6000000 || md5.length() != 32) {
      sendLine("ERR ota usage: OTA BEGIN <bytes 100000..6000000> <md5 hex>");
      return;
    }
    if (s_session.start((size_t)size, md5.c_str(), millis())) {
      s_busy = true;
      s_startMs = millis();
      panelOff();
      Serial1.onReceiveError([](hardwareSerial_error_t e) {
        if (e == UART_FIFO_OVF_ERROR || e == UART_BUFFER_FULL_ERROR) s_errOvf = s_errOvf + 1;
        else if (e == UART_FRAME_ERROR) s_errFrame = s_errFrame + 1;
        else s_errOther = s_errOther + 1;
      });
      Serial.printf("OTA: receiving %ld bytes over the UART, panel dark\n", size);
      sendLine("OK OTA READY");
    } else {
      sendLine(String("ERR ota begin: ") + (s_busy ? "already running" : Update.errorString()));
    }
  } else if (line == "OTA ABORT") {
    bool wasBusy = s_busy;
    s_session.abort();
    sendLine("OK OTA ABORTED");
    if (wasBusy) resumeAfterFailure("aborted by the XIAO");
  } else if (line == "OTA STAT") {
    sendLine(String("OK ota active=") + (s_busy ? 1 : 0) + " bytes=" + s_session.received() + "/" + s_session.total());
  } else {
    sendLine("ERR ota usage: OTA BEGIN <bytes> <md5> | OTA ABORT | OTA STAT");
  }
}

void otaUartFeed(uint8_t b) {
  if (!s_busy) return;
  lumiota::Session::Reply r = s_session.feed(b, millis());
  if (r != lumiota::Session::NONE) finish(r);
}

void otaUartTick() {
  if (!s_busy) return;
  lumiota::Session::Reply r = s_session.poll(millis());  // a frame that stopped in the middle: ask for it again at once
  if (r != lumiota::Session::NONE) finish(r);
  if (s_session.expired(millis())) resumeAfterFailure("no data for 5 s, update dropped");
}
