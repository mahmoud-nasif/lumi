// Lumi's face: two eyes, a mouth and blush cheeks, drawn per pixel into a 480 x 480 RGB565 frame buffer.
// No LVGL. Everything is in pixels of the 480 x 480 panel; the round glass shows the inscribed circle.
#pragma once
#include <stdint.h>

enum Emotion { EMO_NEUTRAL, EMO_HAPPY, EMO_SAD, EMO_ANGRY, EMO_SURPRISED, EMO_SLEEPY, EMO_COUNT };

const char *emotionName(Emotion e);
bool emotionFromName(const char *name, Emotion *out);  // case-insensitive

void faceBegin();
void faceSetEmotion(Emotion e);
Emotion faceEmotion();
void faceSetGaze(float x, float y);  // -1..1, x right, y down. Holds for a few seconds, then idle wandering resumes if auto is on
void faceBlink();
void faceSetTalking(bool on);        // mouth chatters
void faceSetMouth(float open01);     // fixed mouth opening 0..1; a negative value hands the mouth back to the emotion
void faceSetAuto(bool on);           // idle blinking and gaze wandering
bool faceAuto();
void faceTouch(bool down, int x, int y);  // local reaction: look at the finger
void faceReact(Emotion e, uint32_t ms);   // show an emotion for a while, then fall back
void faceGaze(float *x, float *y);        // current (smoothed) gaze

void faceUpdate(float dtSeconds, uint32_t nowMs);  // advance the animation
void faceTimings(float *fillMs, float *copyMs);    // of the last faceRender: background fill, PSRAM copy
void faceRender(uint16_t *fb, int bufIndex);       // draw the current state into frame buffer fb (bufIndex 0 or 1 identifies it)
