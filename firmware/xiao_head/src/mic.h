// PDM microphone on the XIAO ESP32-S3 Sense (clock GPIO42, data GPIO41), 16 kHz, 16 bit, mono.
// Two readers share it, never at once: the Wi-Fi stream on TCP 8101 (src/link.h) and the USB commands rec / level.
#pragma once
#include <stddef.h>
#include <stdint.h>

#define MIC_SAMPLE_RATE 16000

bool micBegin();   // false if the I2S driver did not start
bool micReady();
// Read up to len bytes of little-endian int16 samples. Blocks up to about a second. Returns the bytes read.
size_t micRead(uint8_t *buf, size_t len);
// Throw away this many milliseconds of audio (the PDM filter needs a moment after start).
void micDiscard(uint32_t ms);
// Record for ms milliseconds and report level numbers. rms and peak are in int16 counts (0..32767), dc is the mean offset.
bool micLevel(uint32_t ms, float *rms, int *peak, float *dc);

// One reader at a time: take before micRead / micLevel outside the stream task, give back afterwards.
// False if the Wi-Fi stream has the mic (a client is connected to 8101).
bool micAcquire();
void micRelease();

// Start the stream task (once Wi-Fi is up, after linkBegin()).
bool micStreamBegin();
bool micStreamConnected();
uint32_t micChunksSent();
uint32_t micChunksDropped();
