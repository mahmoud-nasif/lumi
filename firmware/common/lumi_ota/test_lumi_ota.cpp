// Host test of lumi_ota_proto.h:   g++ -std=c++17 -Wall -Wextra -o /tmp/test_lumi_ota test_lumi_ota.cpp && /tmp/test_lumi_ota
#include <stdio.h>
#include <string>
#include <vector>

#include "lumi_ota_proto.h"

using namespace lumiota;

static int failures = 0;
#define CHECK(c)                                                  \
  do {                                                            \
    if (!(c)) {                                                   \
      printf("FAIL line %d: %s\n", __LINE__, #c);                 \
      failures++;                                                 \
    }                                                             \
  } while (0)

struct MemSink : Sink {
  std::vector<uint8_t> data;
  bool begun = false, ended = false, aborted = false, failWrite = false, failEnd = false;
  size_t size = 0;
  bool begin(size_t s, const char *) override { begun = true; size = s; return true; }
  bool write(const uint8_t *d, size_t n) override {
    if (failWrite) return false;
    data.insert(data.end(), d, d + n);
    return true;
  }
  bool end() override { ended = true; return !failEnd; }
  void abort() override { aborted = true; }
};

static const char *MD5 = "0123456789abcdef0123456789abcdef";

static Session::Reply feedAll(Session &s, const uint8_t *d, size_t n, uint32_t t = 0) {
  Session::Reply last = Session::NONE;
  for (size_t i = 0; i < n; i++) {
    Session::Reply r = s.feed(d[i], t);
    if (r != Session::NONE) last = r;
  }
  return last;
}

int main() {
  // CRC-32 check value of the standard test string
  CHECK(crc32Update(0, (const uint8_t *)"123456789", 9) == 0xCBF43926u);
  // chained update equals one call
  CHECK(crc32Update(crc32Update(0, (const uint8_t *)"1234", 4), (const uint8_t *)"56789", 5) == 0xCBF43926u);

  // a frame produced by the Python uploader (pc/lumi_app/face_ota.py, zlib.crc32): the two sides agree byte for byte
  const uint8_t py[] = {0xa5, 0x5a, 0x07, 0x00, 0x08, 0x00, 0x4c, 0x75, 0x6d, 0x69, 0x20, 0x4f, 0x54, 0x41, 0x17, 0xc2, 0x48, 0xf8};
  uint8_t mine[FRAME_MAX];
  size_t n = encodeFrame(mine, 7, (const uint8_t *)"Lumi OTA", 8);
  CHECK(n == sizeof(py) && memcmp(mine, py, n) == 0);
  FrameParser p;
  FrameParser::Result r = FrameParser::NONE;
  for (size_t i = 0; i < sizeof(py); i++) r = p.feed(py[i]);
  CHECK(r == FrameParser::FRAME_OK && p.seq() == 7 && p.length() == 8 && memcmp(p.payload(), "Lumi OTA", 8) == 0);

  // limits
  CHECK(encodeFrame(mine, 0, py, 0) == 0);
  std::vector<uint8_t> big(CHUNK_MAX + 1, 1);
  CHECK(encodeFrame(mine, 0, big.data(), big.size()) == 0);
  CHECK(encodeFrame(mine, 0, big.data(), CHUNK_MAX) == FRAME_MAX);

  // a whole image of 2500 bytes in chunks of 1024: ACK, ACK, DONE; the sink holds the same bytes
  {
    std::vector<uint8_t> img(2500);
    for (size_t i = 0; i < img.size(); i++) img[i] = (uint8_t)(i * 31 + 7);
    MemSink sink;
    Session s(sink);
    CHECK(s.start(img.size(), MD5, 0));
    CHECK(!s.start(img.size(), MD5, 0));  // already running
    uint16_t seq = 0;
    Session::Reply rep = Session::NONE;
    for (size_t off = 0; off < img.size(); off += CHUNK_MAX, seq++) {
      size_t len = img.size() - off < CHUNK_MAX ? img.size() - off : CHUNK_MAX;
      size_t fl = encodeFrame(mine, seq, img.data() + off, len);
      rep = feedAll(s, mine, fl);
      if (off + len < img.size()) CHECK(rep == Session::ACK && s.replySeq() == seq);
    }
    CHECK(rep == Session::DONE && sink.ended && sink.data == img && !s.active() && s.naks() == 0);
  }

  // an image of 3 chunks of the real size (the last one short)
  {
    std::vector<uint8_t> img(2 * CHUNK_MAX + 77);
    for (size_t i = 0; i < img.size(); i++) img[i] = (uint8_t)(i ^ (i >> 8));
    MemSink sink;
    Session s(sink);
    s.start(img.size(), MD5, 0);
    uint8_t f[FRAME_MAX];
    Session::Reply rep = Session::NONE;
    for (size_t off = 0, seq = 0; off < img.size(); seq++, off += CHUNK_MAX) {
      size_t len = img.size() - off < CHUNK_MAX ? img.size() - off : CHUNK_MAX;
      rep = feedAll(s, f, encodeFrame(f, (uint16_t)seq, img.data() + off, len));
    }
    CHECK(rep == Session::DONE && sink.data == img);
  }

  // damaged frame: NAK for the expected seq, then the repeat is accepted
  {
    MemSink sink;
    Session s(sink);
    s.start(10, MD5, 0);
    uint8_t f[FRAME_MAX];
    size_t fl = encodeFrame(f, 0, (const uint8_t *)"0123456789", 10);
    f[8] ^= 0x40;  // flip a payload bit
    CHECK(feedAll(s, f, fl) == Session::NAK && s.replySeq() == 0 && sink.data.empty() && s.naks() == 1);
    fl = encodeFrame(f, 0, (const uint8_t *)"0123456789", 10);
    CHECK(feedAll(s, f, fl) == Session::DONE && sink.data.size() == 10);
  }

  // lost ack: the same frame again is confirmed, not stored twice
  {
    MemSink sink;
    Session s(sink);
    s.start(20, MD5, 0);
    uint8_t f[FRAME_MAX];
    size_t fl = encodeFrame(f, 0, (const uint8_t *)"0123456789", 10);
    CHECK(feedAll(s, f, fl) == Session::ACK);
    CHECK(feedAll(s, f, fl) == Session::ACK && s.replySeq() == 0 && sink.data.size() == 10);
    fl = encodeFrame(f, 1, (const uint8_t *)"abcdefghij", 10);
    CHECK(feedAll(s, f, fl) == Session::DONE && sink.data.size() == 20);
  }

  // a frame that stops in the middle (bytes lost): NAK after the gap, then a clean frame is accepted
  {
    MemSink sink;
    Session s(sink);
    s.start(10, MD5, 0);
    uint8_t f[FRAME_MAX];
    size_t fl = encodeFrame(f, 0, (const uint8_t *)"0123456789", 10);
    for (size_t i = 0; i < fl - 5; i++) CHECK(s.feed(f[i], 100) == Session::NONE);
    CHECK(s.poll(120) == Session::NONE);  // 20 ms: still waiting
    CHECK(s.poll(131) == Session::NAK && s.replySeq() == 0 && s.gaps() == 1);
    CHECK(s.poll(500) == Session::NONE);  // not in a frame any more
    CHECK(feedAll(s, f, fl, 600) == Session::DONE && sink.data.size() == 10);
  }

  // out of order: NAK names the seq that is expected
  {
    MemSink sink;
    Session s(sink);
    s.start(20, MD5, 0);
    uint8_t f[FRAME_MAX];
    size_t fl = encodeFrame(f, 3, (const uint8_t *)"0123456789", 10);
    CHECK(feedAll(s, f, fl) == Session::NAK && s.replySeq() == 0 && sink.data.empty());
  }

  // garbage before the frame and a frame that is too long for the announced size
  {
    MemSink sink;
    Session s(sink);
    s.start(5, MD5, 0);
    uint8_t junk[] = {0x00, 0xA5, 0xA5, 0x13, 0x37, 0xFF};
    CHECK(feedAll(s, junk, sizeof(junk)) != Session::DONE);
    uint8_t f[FRAME_MAX];
    size_t fl = encodeFrame(f, 0, (const uint8_t *)"0123456789", 10);
    CHECK(feedAll(s, f, fl) == Session::FAIL && sink.aborted && !s.active());
  }

  // sink errors fail the update
  {
    MemSink sink;
    sink.failEnd = true;
    Session s(sink);
    s.start(4, MD5, 0);
    uint8_t f[FRAME_MAX];
    size_t fl = encodeFrame(f, 0, (const uint8_t *)"abcd", 4);
    CHECK(feedAll(s, f, fl) == Session::FAIL && !s.active());
    MemSink sink2;
    sink2.failWrite = true;
    Session s2(sink2);
    s2.start(4, MD5, 0);
    CHECK(feedAll(s2, f, fl) == Session::FAIL && sink2.aborted);
  }

  // bad start arguments
  {
    MemSink sink;
    Session s(sink);
    CHECK(!s.start(0, MD5, 0));
    CHECK(!s.start(100, "short", 0));
    CHECK(!sink.begun);
  }

  // silence: after 5 s the update is dropped (once), earlier it is not
  {
    MemSink sink;
    Session s(sink);
    s.start(100, MD5, 1000);
    CHECK(!s.expired(5999));
    CHECK(s.expired(6000) && sink.aborted && !s.active());
    CHECK(!s.expired(9000));
  }

  printf(failures ? "%d FAILED\n" : "all lumi_ota tests passed\n", failures);
  return failures ? 1 : 0;
}
