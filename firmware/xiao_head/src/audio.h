// Speaker output through a MAX98357A I2S amp (Adafruit 3006).
// Wiring (docs/HARDWARE.md): BCLK <- D0 (GPIO1), LRC <- D1 (GPIO2), DIN <- D2 (GPIO3), VIN <- 5 V, GND <- GND,
// SD and GAIN left open (SD open = left and right mixed to mono, GAIN open = 9 dB).
//
// One persistent player owns the amp: its own task, a 1 s ring buffer fed from TCP port 8102 (src/link.h), and one I2S TX
// driver. Test tones are mixed in by the same task, so there is never a second I2S driver. The I2S clock is stopped after
// 2 s of silence, which mutes the amp, so an idle amp stays quiet as before.
#pragma once
#include <stddef.h>
#include <stdint.h>

#define AUDIO_BCLK_PIN D0
#define AUDIO_LRC_PIN D1
#define AUDIO_DIN_PIN D2
#define AUDIO_RATE 16000
#define AUDIO_MAX_MS 3000          // one tone call blocks for this long at most
#define AUDIO_MAX_VOLUME 60        // percent of full scale: a small speaker on 5 V gets loud and distorted well before that
#define AUDIO_DEFAULT_SPEECH_VOLUME 40  // "vol" percent; vol 100 = AUDIO_MAX_VOLUME percent of full scale

// Start the player task (from setup(); works without Wi-Fi, for tones). False if the task or the buffer could not be made.
bool audioBegin();

// Play a sine of freq_hz (100..4000) for ms (50..AUDIO_MAX_MS) at volume percent (1..AUDIO_MAX_VOLUME), with a 10 ms fade at both ends.
// Blocks until finished. False if the I2S driver did not start or the numbers are out of range.
// Mixed with any speech that is playing; produces EV SPK START / END like speech does.
bool audioTone(uint16_t freq_hz, uint16_t ms, uint8_t volume_percent);

void audioSetVolume(int percent);  // speech volume 0..100, clamped
int audioVolume();
void audioSpeakerStop();           // barge-in: flush the buffer and stop the sound now. Safe from any task.

bool audioPlaying();               // between EV SPK START and EV SPK END
uint32_t audioPlayCount();         // goes up at every EV SPK START
int audioMouthLevel();             // 0..100 from the loudness of the last ~60 ms played
uint32_t audioUnderruns();         // the ring ran dry during playback and the data came back within 150 ms
uint32_t audioBufferedMs();
bool audioSpeakerConnected();
bool audioAmpOn();                 // I2S clock running
size_t audioStateJson(char *out, size_t outSize);  // the "spk" command reply
