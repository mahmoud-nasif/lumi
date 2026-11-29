// Face board update over the UART (the XIAO relays the new image). No Arduino or ESP types in here, so it also builds on the PC:
// firmware/common/lumi_ota/test_lumi_ota.cpp runs the receiver against known frames.
//
// Frame, XIAO -> face board:   A5 5A | seq (u16 LE) | len (u16 LE, 1..4096) | payload | crc32 (u32 LE)
// The CRC covers seq, len and payload (zlib / IEEE CRC-32). The face board answers every frame with one text line:
//   "#A <seq>"  frame stored (also for a repeated frame whose ack got lost)
//   "#N <seq>"  frame damaged or out of order, send <seq> again
//   "#D wr=<ms> max=<ms> end=<ms> naks=<n>"  last frame stored, image checked (MD5), board restarts into the new firmware; the numbers are
//               the time spent in flash writes (all, the slowest one), in the final check, and the frames asked for again
//   "#F <why>"  update failed, the running firmware stays
// The session starts with the text line "OTA BEGIN <size> <md5 hex>" and ends with "OTA ABORT" (see firmware/face_board/src/ota_uart.cpp).
#pragma once
#include <stddef.h>
#include <stdint.h>
#include <string.h>

namespace lumiota {

static const uint8_t SOF0 = 0xA5, SOF1 = 0x5A;
static const size_t CHUNK_MAX = 4096;  // one flash sector: a frame needs one erase, not four
static const size_t HEADER_LEN = 6, TRAILER_LEN = 4;
static const size_t FRAME_MAX = HEADER_LEN + CHUNK_MAX + TRAILER_LEN;

inline uint32_t crc32Update(uint32_t crc, const uint8_t *d, size_t n) {  // call with crc = 0 first; chainable
  crc = ~crc;
  for (size_t i = 0; i < n; i++) {
    crc ^= d[i];
    for (int k = 0; k < 8; k++) crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
  }
  return ~crc;
}

// Writes one frame to out (FRAME_MAX bytes are enough) and returns its length; 0 when len is 0 or above CHUNK_MAX.
inline size_t encodeFrame(uint8_t *out, uint16_t seq, const uint8_t *payload, size_t len) {
  if (len == 0 || len > CHUNK_MAX) return 0;
  out[0] = SOF0;
  out[1] = SOF1;
  out[2] = (uint8_t)(seq & 0xFF);
  out[3] = (uint8_t)(seq >> 8);
  out[4] = (uint8_t)(len & 0xFF);
  out[5] = (uint8_t)(len >> 8);
  memcpy(out + HEADER_LEN, payload, len);
  uint32_t crc = crc32Update(0, out + 2, 4 + len);
  for (int i = 0; i < 4; i++) out[HEADER_LEN + len + i] = (uint8_t)(crc >> (8 * i));
  return HEADER_LEN + len + TRAILER_LEN;
}

// Byte-fed frame parser. After FRAME_BAD it looks for the next A5 5A (a damaged frame costs one NAK, the sender repeats it).
class FrameParser {
 public:
  enum Result { NONE, FRAME_OK, FRAME_BAD };

  void reset() { state_ = S_SOF0; }
  bool inFrame() const { return state_ != S_SOF0; }  // a frame has started and is not complete

  Result feed(uint8_t b) {
    switch (state_) {
      case S_SOF0:
        if (b == SOF0) state_ = S_SOF1;
        return NONE;
      case S_SOF1:
        state_ = b == SOF1 ? S_HEAD : (b == SOF0 ? S_SOF1 : S_SOF0);
        pos_ = 0;
        return NONE;
      case S_HEAD:
        buf_[pos_++] = b;
        if (pos_ < 4) return NONE;
        seq_ = (uint16_t)(buf_[0] | (buf_[1] << 8));
        len_ = (uint16_t)(buf_[2] | (buf_[3] << 8));
        if (len_ == 0 || len_ > CHUNK_MAX) {
          state_ = S_SOF0;
          return FRAME_BAD;
        }
        pos_ = 0;
        state_ = S_BODY;
        return NONE;
      case S_BODY:
        payload_[pos_++] = b;
        if (pos_ >= len_) {
          pos_ = 0;
          state_ = S_CRC;
        }
        return NONE;
      case S_CRC: {
        crcIn_[pos_++] = b;
        if (pos_ < 4) return NONE;
        state_ = S_SOF0;
        uint32_t got = (uint32_t)crcIn_[0] | ((uint32_t)crcIn_[1] << 8) | ((uint32_t)crcIn_[2] << 16) | ((uint32_t)crcIn_[3] << 24);
        uint8_t head[4] = {(uint8_t)(seq_ & 0xFF), (uint8_t)(seq_ >> 8), (uint8_t)(len_ & 0xFF), (uint8_t)(len_ >> 8)};
        uint32_t want = crc32Update(crc32Update(0, head, 4), payload_, len_);
        return got == want ? FRAME_OK : FRAME_BAD;
      }
    }
    return NONE;
  }

  uint16_t seq() const { return seq_; }
  const uint8_t *payload() const { return payload_; }
  size_t length() const { return len_; }

 private:
  enum State { S_SOF0, S_SOF1, S_HEAD, S_BODY, S_CRC } state_ = S_SOF0;
  uint8_t buf_[4] = {0}, crcIn_[4] = {0};
  uint8_t payload_[CHUNK_MAX];
  uint16_t seq_ = 0, len_ = 0;
  size_t pos_ = 0;
};

// Where the image goes (the face board: the Update library; the test: a buffer).
class Sink {
 public:
  virtual ~Sink() {}
  virtual bool begin(size_t size, const char *md5Hex) = 0;
  virtual bool write(const uint8_t *data, size_t len) = 0;
  virtual bool end() = 0;  // checks the MD5 and activates the new image
  virtual void abort() = 0;
};

// One update on the receiving side. feed() every byte that arrives while active(); send the line that reply() names.
class Session {
 public:
  enum Reply { NONE, ACK, NAK, DONE, FAIL };
  static const uint32_t IDLE_TIMEOUT_MS = 5000;
  static const uint32_t GAP_MS = 30;  // no byte for this long inside a frame: bytes were lost, drop the frame and ask for it again at once

  explicit Session(Sink &sink) : sink_(sink) {}

  bool start(size_t size, const char *md5Hex, uint32_t nowMs) {
    if (active_ || size == 0 || strlen(md5Hex) != 32) return false;
    if (!sink_.begin(size, md5Hex)) return false;
    size_ = size;
    got_ = 0;
    expect_ = 0;
    naks_ = 0;
    gaps_ = 0;
    active_ = true;
    parser_.reset();
    lastGoodMs_ = nowMs;
    return true;
  }

  Reply feed(uint8_t b, uint32_t nowMs) {
    if (!active_) return NONE;
    lastByteMs_ = nowMs;
    FrameParser::Result r = parser_.feed(b);
    if (r == FrameParser::NONE) return NONE;
    if (r == FrameParser::FRAME_BAD) {
      naks_++;
      return answer(NAK, expect_);
    }
    lastGoodMs_ = nowMs;
    uint16_t seq = parser_.seq();
    if (seq == (uint16_t)(expect_ - 1) && expect_ != 0) return answer(ACK, seq);  // the ack was lost: confirm again, store nothing
    if (seq != expect_) {
      naks_++;
      return answer(NAK, expect_);
    }
    if (got_ + parser_.length() > size_ || !sink_.write(parser_.payload(), parser_.length())) {
      sink_.abort();
      active_ = false;
      return answer(FAIL, 0);
    }
    got_ += parser_.length();
    expect_++;
    if (got_ == size_) {
      active_ = false;
      return sink_.end() ? answer(DONE, seq) : answer(FAIL, 0);
    }
    return answer(ACK, seq);
  }

  // Call regularly: when a frame stopped in the middle (bytes lost on the wire) the parser is reset and NAK comes back at once, instead of
  // the sender waiting out its timeout. Returns NAK (send "#N <replySeq>") or NONE.
  Reply poll(uint32_t nowMs) {
    if (!active_ || !parser_.inFrame() || (uint32_t)(nowMs - lastByteMs_) < GAP_MS) return NONE;
    parser_.reset();
    gaps_++;
    naks_++;
    return answer(NAK, expect_);
  }

  // true once when the sender went silent: the update is dropped and the running firmware carries on
  bool expired(uint32_t nowMs) {
    if (!active_ || (uint32_t)(nowMs - lastGoodMs_) < IDLE_TIMEOUT_MS) return false;
    abort();
    return true;
  }

  void abort() {
    if (active_) sink_.abort();
    active_ = false;
  }

  bool active() const { return active_; }
  Reply reply() const { return reply_; }
  uint16_t replySeq() const { return replySeq_; }
  size_t received() const { return got_; }
  uint32_t naks() const { return naks_; }
  uint32_t gaps() const { return gaps_; }  // frames dropped because the bytes stopped in the middle
  size_t total() const { return size_; }

 private:
  Reply answer(Reply r, uint16_t seq) {
    reply_ = r;
    replySeq_ = seq;
    return r;
  }

  Sink &sink_;
  FrameParser parser_;
  size_t size_ = 0, got_ = 0;
  uint16_t expect_ = 0, replySeq_ = 0;
  uint32_t naks_ = 0, gaps_ = 0, lastByteMs_ = 0;
  uint32_t lastGoodMs_ = 0;
  bool active_ = false;
  Reply reply_ = NONE;
};

}  // namespace lumiota
