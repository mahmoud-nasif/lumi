// Lumi's face, "visor" look (dark navy visor, ring eyes with a glint, solid mouth in the ring colour): eyes, brows, hearts, stars, ...
// are sprites baked on the PC by pc/make_face_assets.py, mouths and blush are drawn per pixel. Everything moves with springs.
// Panel coordinates: 480 x 480, the round glass shows the inscribed circle.
// Earlier looks: firmware/face_board_glass_v1/ (glass) and firmware/face_board_flat_v1/ (flat dots).
#pragma once
#include <stdint.h>

enum Emotion {
  EMO_NEUTRAL, EMO_HAPPY, EMO_LOVE, EMO_SURPRISED, EMO_SAD, EMO_ANGRY, EMO_SLEEPY, EMO_DIZZY, EMO_WINK, EMO_COOL, EMO_LAUGH, EMO_THINK, EMO_COUNT
};

const char *emotionName(Emotion e);
bool emotionFromName(const char *name, Emotion *out);  // case-insensitive; "wow" is accepted for surprised

void faceBegin();
void faceSetEmotion(Emotion e);       // switches under a quick blink
Emotion faceEmotion();                // the face that was asked for
Emotion faceShown();                  // the face on screen (a touch reaction can override the one asked for)
void faceSetGaze(float x, float y);   // -1..1, x right, y down; held 5 s, then idle wandering resumes if auto is on
void faceBlink();
void faceSetTalking(bool on);         // mouth chatters
void faceSetMouth(float open01);      // fixed mouth opening 0..1; negative = back to the emotion's mouth
void faceSetAuto(bool on);            // idle blinking, gaze wandering and glints
bool faceAuto();
void faceTouch(bool down, int x, int y);  // look at the finger
void faceReact(Emotion e, uint32_t ms);   // show an emotion for a while, then fall back
void faceClearReact();                    // end a running reaction now
void faceSetListening(bool on, uint32_t ms);  // the listening ring at the rim of the display (pulses); switches itself off after ms
bool faceListening();
void faceGaze(float *x, float *y);        // current (spring) gaze

void faceUpdate(float dtSeconds, uint32_t nowMs);
void faceTimings(float *fillMs, float *copyMs);   // of the last faceRender
void faceRender(uint16_t *fb, int bufIndex);      // draw the current state into frame buffer fb (bufIndex 0 or 1 identifies it)
