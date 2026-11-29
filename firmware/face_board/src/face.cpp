#include "face.h"

#include <Arduino.h>
#include <math.h>
#include <string.h>
#include <strings.h>

#include "lumi_assets.h"

// Sprite data: premultiplied RGB565 plane, then an 8 bit alpha plane, per sprite (see pc/make_face_assets.py).
extern const uint8_t g_blob_flash[] asm("_binary_assets_lumi_bin_start");
extern const uint8_t g_blob_flash_end[] asm("_binary_assets_lumi_bin_end");
static const uint8_t *g_blob = g_blob_flash;   // moved to PSRAM at start: flash reads are too slow for 60k pixels a frame

static const int W = 480, H = 480;
static const float EYE_Y0 = 222.0f;   // eye centre height in pc/face_visor_style.py (EY); every y below is in that picture's coordinates

#define RGB565(r, g, b) ((uint16_t)((((r) & 0xF8) << 8) | (((g) & 0xFC) << 3) | ((b) >> 3)))

// ---------------------------------------------------------------- palettes: body colour and the lighter lower-right colour (COL in face_visor_style.py)
struct VPal {
  uint8_t mid[3], lit[3];
};
enum { P_BLUE, P_AQUA, P_PINK, P_PERI, P_RED, P_LILAC, P_GOLD, P_TONGUE, P_COUNT };
static const VPal PALS[P_COUNT] = {
    {{108, 182, 244}, {214, 236, 255}},   // blue
    {{104, 220, 228}, {206, 255, 250}},   // aqua
    {{255, 120, 168}, {255, 214, 232}},   // pink
    {{118, 146, 238}, {204, 214, 255}},   // periwinkle (sad)
    {{255, 96, 82}, {255, 196, 176}},     // red (angry)
    {{168, 140, 255}, {224, 212, 255}},   // lilac (sleepy)
    {{255, 204, 86}, {255, 240, 190}},    // gold (laugh)
    {{255, 112, 160}, {255, 196, 218}},   // tongue inside the laughing mouth
};

// f^1.4 * 0.55 and f^1.2 * 0.85 in 1/256, f = 0..1 in 64 steps (the "paint" brush of the preview)
static uint16_t s_k14[64], s_k12[64];

// background: dark navy, lighter towards the middle (background() in the preview). Indexed by squared distance from (240, 250) / 64,
// four dither variants (2 x 2 ordered) because RGB565 would otherwise show rings in such a gentle gradient.
static const int BG_N = 1060;
static uint16_t s_bg[4][BG_N];
static int32_t s_dx2[240];

// The listening ring (preview L2): a thin bright aqua line at radius 229 with a soft halo around it. One entry per quarter pixel of radius from 205:
// r, g, b, alpha (0..255) of the line and halo combined.
static const int RING_R0 = 205, RING_N = 160;
static uint8_t s_ring[RING_N][4];

static void buildRing();

static void buildLuts() {
  for (int i = 0; i < RING_N; i++) {
    float r = RING_R0 + i * 0.25f;
    float core = fmaxf(0.0f, fminf(1.0f, 2.9f - fabsf(r - 229.0f))) * 0.95f;
    float e = (229.0f - r) / 10.0f;
    float halo = r < 236.0f ? expf(-e * e) * 0.34f : 0.0f;
    float a = 1.0f - (1.0f - core) * (1.0f - halo);
    float wc = a > 0 ? core / a : 0.0f;   // share of the bright line colour (206 255 250) against the halo colour (104 220 228)
    s_ring[i][0] = (uint8_t)(104 + (206 - 104) * wc);
    s_ring[i][1] = (uint8_t)(220 + (255 - 220) * wc);
    s_ring[i][2] = (uint8_t)(228 + (250 - 228) * wc);
    s_ring[i][3] = (uint8_t)(a * 255.0f + 0.5f);
  }
  for (int i = 0; i < 64; i++) {
    float f = i / 63.0f;
    s_k14[i] = (uint16_t)(powf(f, 1.4f) * 0.55f * 256.0f + 0.5f);
    s_k12[i] = (uint16_t)(powf(f, 1.2f) * 0.85f * 256.0f + 0.5f);
  }
  static const float THR[4] = {0.125f, 0.625f, 0.875f, 0.375f};
  for (int i = 0; i < BG_N; i++) {
    float r = sqrtf(i * 64.0f + 32.0f) / 260.0f;
    float t = powf(fmaxf(1.0f - r, 0.0f), 1.3f);
    float c[3] = {8 + (20 - 8) * t, 12 + (29 - 12) * t, 24 + (50 - 24) * t};
    for (int p = 0; p < 4; p++) {
      int r5 = (int)(c[0] * 31.0f / 255.0f + THR[p]), g6 = (int)(c[1] * 63.0f / 255.0f + THR[p]), b5 = (int)(c[2] * 31.0f / 255.0f + THR[p]);
      s_bg[p][i] = (uint16_t)((r5 << 11) | (g6 << 5) | b5);
    }
  }
  for (int x = 0; x < 240; x++) {
    float d = x + 0.5f - 240.0f;
    s_dx2[x] = (int32_t)(d * d);
  }
}

// ---------------------------------------------------------------- the faces
enum MouthKind { M_CRESCENT, M_WAVY, M_O, M_D, M_SNORE };
enum { PR_TEAR = 1, PR_ZZZ = 2, PR_STARS = 4, PR_TONGUE = 16, PR_HAND = 32 };
enum EyeKind { EK_SPRITES, EK_SPIRAL, EK_SHADES };

struct Emo {
  const char *name;
  uint8_t pal;                // colour of the mouth
  int16_t eyeL, eyeR;         // sprite ids, -1: none
  uint8_t kind;
  float dy, gap;              // eye centre offset from EYE_Y0, eye centre distance from the middle
  int16_t browL, browR;       // sprite ids, -1: none
  float cheek, cheekDx, cheekY;   // blush strength, distance from the middle, height
  uint8_t spkMask;            // sparkles: bit 0 left eye, bit 1 right eye
  float spkDx, spkDy, spkS;   // ... offset from the eye centre, scale of the 15 px sparkle
  uint8_t mouth;
  float my, mw, mk, mth;      // mouth height, half width, curve (positive: smile), thickness at the ends; the open mouth uses `open`
  float open, gyBias;
  uint8_t props;
};

static const Emo EMOS[EMO_COUNT] = {
    // name       pal      eyeL             eyeR             kind        dy   gap  browL            browR            cheek dx   y    spk  dx  dy   s      mouth       my   mw  mk    mth  open  gyB   props
    {"neutral",   P_BLUE,  SPR_RING_BLUE,   SPR_RING_BLUE,   EK_SPRITES, 0,   96,  -1,              -1,              0.0f, 0,   0,   0,   0,  0,   0.0f,  M_CRESCENT, 278, 24, 7,    5.0f, 0.0f, 0.0f,  0},
    {"happy",     P_AQUA,  SPR_ARCH_AQUA,   SPR_ARCH_AQUA,   EK_SPRITES, 0,   96,  -1,              -1,              0.30f, 148, 292, 3,   46, -52, 0.87f, M_CRESCENT, 284, 38, 18,   6.5f, 0.0f, 0.0f,  0},
    {"love",      P_PINK,  SPR_HEART_PINK,  SPR_HEART_PINK,  EK_SPRITES, 0,   96,  -1,              -1,              0.34f, 148, 296, 3,   52, -50, 0.80f, M_CRESCENT, 286, 30, 13,   5.5f, 0.0f, 0.0f,  0},
    {"surprised", P_BLUE,  SPR_RING_WOW,    SPR_RING_WOW,    EK_SPRITES, -4,  102, SPR_BROW_SURP,   SPR_BROW_SURP,   0.0f, 0,   0,   0,   0,  0,   0.0f,  M_O,        284, 17, 0,    0.0f, 0.8f, 0.0f,  0},
    {"sad",       P_PERI,  SPR_RING_PERI_L, SPR_RING_PERI_R, EK_SPRITES, 12,  96,  SPR_BROW_SAD_L,  SPR_BROW_SAD_R,  0.0f, 0,   0,   0,   0,  0,   0.0f,  M_CRESCENT, 304, 32, -10,  5.0f, 0.0f, 0.25f, PR_TEAR},
    {"angry",     P_RED,   SPR_RING_RED_L,  SPR_RING_RED_R,  EK_SPRITES, 10,  96,  SPR_BROW_ANGRY_L, SPR_BROW_ANGRY_R, 0.0f, 0,   0,   0,   0,  0,   0.0f,  M_CRESCENT, 308, 36, -12,  5.5f, 0.0f, 0.0f,  0},
    {"sleepy",    P_LILAC, SPR_ARCH_DOWN_LILAC, SPR_ARCH_DOWN_LILAC, EK_SPRITES, 0, 96, -1,            -1,              0.0f, 0,   0,   0,   0,  0,   0.0f,  M_SNORE,    288, 15, 0,    0.0f, 0.0f, 0.0f,  PR_ZZZ},
    {"dizzy",     P_BLUE,  SPR_SPIRAL_0,    SPR_SPIRAL_0,    EK_SPIRAL,  0,   96,  -1,              -1,              0.0f, 0,   0,   0,   0,  0,   0.0f,  M_WAVY,     300, 38, 6,    4.6f, 0.0f, 0.0f,  PR_STARS | PR_TONGUE},
    {"wink",      P_AQUA,  SPR_RING_AQUA,   SPR_ARCH_AQUA,   EK_SPRITES, 0,   96,  -1,              -1,              0.30f, 148, 292, 2,   46, -52, 0.80f, M_CRESCENT, 284, 34, 15,   6.0f, 0.0f, 0.0f,  0},
    {"cool",      P_BLUE,  -1,              -1,              EK_SHADES,  0,   96,  -1,              -1,              0.0f, 0,   0,   0,   0,  0,   0.0f,  M_CRESCENT, 296, 28, 11,   5.5f, 0.0f, 0.0f,  0},
    {"laugh",     P_GOLD,  SPR_CHEV_L,      SPR_CHEV_R,      EK_SPRITES, 0,   96,  -1,              -1,              0.36f, 154, 300, 0,   0,  0,   0.0f,  M_D,        268, 58, 0,    0.0f, 0.0f, 0.0f,  0},
    // thinking: eyes rolled up and scanning, the brows trade places, a flat mouth, the whole face sways, a hand rests its index finger on the chin
    {"think",     P_BLUE,  SPR_RING_BLUE,   SPR_RING_BLUE,   EK_SPRITES, -4,  96,  SPR_BROW_THINK_L, SPR_BROW_THINK_R, 0.0f, 0,   0,   0,   0,   0,   0.0f,  M_CRESCENT, 292, 17, 0,    4.4f, 0.0f, 0.0f,  PR_HAND},
};

const char *emotionName(Emotion e) { return e >= 0 && e < EMO_COUNT ? EMOS[e].name : "?"; }

bool emotionFromName(const char *name, Emotion *out) {
  if (strcasecmp(name, "wow") == 0) {
    *out = EMO_SURPRISED;
    return true;
  }
  for (int i = 0; i < EMO_COUNT; i++) {
    if (strcasecmp(name, EMOS[i].name) == 0) {
      *out = (Emotion)i;
      return true;
    }
  }
  return false;
}

// ---------------------------------------------------------------- springs and state
struct Spring {
  float x = 0, v = 0, t = 0, w = 24.0f, z = 0.55f;
  void step(float dt) {
    for (int i = 0; i < 4; i++) {
      float h = dt / 4;
      v += (w * w * (t - x) - 2 * z * w * v) * h;
      x += v * h;
    }
  }
};

enum { K_DY, K_GAP, K_MY, K_MW, K_MK, K_MTH, K_OPEN, K_BROWA, K_CHEEK, K_SPARK, N_K };
static Spring s_k[N_K];
static Spring s_gx, s_gy;

static Emotion s_base = EMO_NEUTRAL;    // what was asked for
static Emotion s_react = EMO_NEUTRAL;
static uint32_t s_reactUntil = 0;
static int s_cur = EMO_NEUTRAL;         // face currently shown (sprites, props)
static int s_pending = -1;
static uint32_t s_switchAt = 0;

static uint32_t s_blinkT0 = 0;
static bool s_blinking = false;
static uint32_t s_blink2At = 0;         // second blink of a double blink
static uint32_t s_nextBlink = 0;
static uint32_t s_nextWander = 0, s_gazeHoldUntil = 0;
static uint32_t s_bootMs = 0;
static float s_blink = 0;

static bool s_auto = true, s_talking = false;
static bool s_listening = false;                 // the ring at the rim
static uint32_t s_listenUntil = 0;
static const float THINK_S = 2.4f;               // one cycle of the thinking animation: eye scan, brow swap, sway, two taps of the finger
static float s_mouthManual = -1, s_talkPhase = 0, s_spin = 0, s_orbit = 0, s_lt = 0;
static float s_ox = 0, s_oy = 0, s_mo = 1.0f, s_speakLvl = 0;
static const float SNORE_S = 3.4f;   // length of one snore, seconds

static float frand(float lo, float hi) { return lo + (hi - lo) * (float)(esp_random() & 0xFFFF) / 65535.0f; }
static float clampf(float v, float lo, float hi) { return v < lo ? lo : (v > hi ? hi : v); }

static void applyTargets(int e) {
  const Emo &m = EMOS[e];
  s_k[K_DY].t = m.dy;
  s_k[K_GAP].t = m.gap;
  s_k[K_MY].t = m.my;
  s_k[K_MW].t = m.mw;
  s_k[K_MK].t = m.mk;
  s_k[K_MTH].t = m.mth;
  s_k[K_OPEN].t = m.open;
  s_k[K_BROWA].t = m.browL >= 0 ? 1.0f : 0.0f;
  s_k[K_CHEEK].t = m.cheek;
  s_k[K_SPARK].t = m.spkMask ? 1.0f : 0.0f;
}

void faceBegin() {
  size_t n = (size_t)(g_blob_flash_end - g_blob_flash);
  uint8_t *copy = (uint8_t *)heap_caps_malloc(n, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
  if (copy) {
    memcpy(copy, g_blob_flash, n);
    g_blob = copy;
  }
  buildLuts();
  buildRing();
  for (int i = 0; i < N_K; i++) {
    s_k[i].w = 26.0f;
    s_k[i].z = 0.5f;
  }
  s_k[K_CHEEK].w = 18.0f;
  s_k[K_SPARK].w = 18.0f;
  s_gx.w = s_gy.w = 36.0f;
  s_gx.z = s_gy.z = 0.42f;
  s_cur = EMO_NEUTRAL;
  applyTargets(s_cur);
  for (int i = 0; i < N_K; i++) s_k[i].x = s_k[i].t;
  s_bootMs = millis();
  s_nextBlink = s_bootMs + 2500;
  s_nextWander = s_bootMs + 1800;
}

void faceSetEmotion(Emotion e) { s_base = e; }
Emotion faceEmotion() { return s_base; }
Emotion faceShown() { return (Emotion)s_cur; }

void faceSetGaze(float x, float y) {
  s_gx.t = clampf(x, -1.0f, 1.0f);
  s_gy.t = clampf(y, -1.0f, 1.0f);
  s_gazeHoldUntil = millis() + 5000;
}

void faceBlink() {
  if (!s_blinking) {
    s_blinking = true;
    s_blinkT0 = millis();
  }
}

void faceSetTalking(bool on) { s_talking = on; }
void faceSetMouth(float open01) { s_mouthManual = open01 < 0 ? -1 : fminf(open01, 1.0f); }
void faceSetAuto(bool on) { s_auto = on; }
bool faceAuto() { return s_auto; }
void faceGaze(float *x, float *y) {
  *x = s_gx.x;
  *y = s_gy.x;
}

void faceReact(Emotion e, uint32_t ms) {
  s_react = e;
  s_reactUntil = millis() + ms;
}

void faceClearReact() { s_reactUntil = 0; }
void faceSetListening(bool on, uint32_t ms) {
  s_listening = on;
  s_listenUntil = millis() + ms;
}
bool faceListening() { return s_listening; }

void faceTouch(bool down, int x, int y) {
  if (down) {
    s_gx.t = clampf((x - 240.0f) / 200.0f, -1.0f, 1.0f);
    s_gy.t = clampf((y - 240.0f) / 200.0f, -1.0f, 1.0f);
    s_gazeHoldUntil = millis() + 1500;
  }
}

static float blinkEnv(uint32_t now) {
  const float close = 55, hold = 20, open = 85;
  float u = (float)(now - s_blinkT0);
  if (u < close) return u / close;
  if (u < close + hold) return 1.0f;
  if (u < close + hold + open) return 1.0f - (u - close - hold) / open;
  return -1.0f;  // finished
}

void faceUpdate(float dt, uint32_t now) {
  // which face should be showing; a change happens under a blink
  Emotion want = (s_reactUntil > now) ? s_react : s_base;
  if ((int)want != s_cur && (int)want != s_pending) {
    s_pending = (int)want;
    s_switchAt = now + 60;
    faceBlink();
  }
  if (s_pending >= 0 && now >= s_switchAt) {
    s_cur = s_pending;
    s_pending = -1;
    applyTargets(s_cur);
  }
  const Emo &m = EMOS[s_cur];

  // mouth: talking and manual override
  if (s_talking) {
    s_talkPhase += dt;
    float a = fabsf(sinf(s_talkPhase * 9.0f)) * fabsf(sinf(s_talkPhase * 5.3f + 1.0f));
    s_k[K_OPEN].t = 0.12f + 0.62f * a;
  } else if (s_mouthManual >= 0) {
    s_k[K_OPEN].t = s_mouthManual;
  } else {
    s_k[K_OPEN].t = m.open;
  }

  // idle behaviour
  if (s_auto) {
    if (now >= s_nextBlink && !s_blinking) {
      faceBlink();
      if ((esp_random() & 7) == 0) s_blink2At = now + 190;   // now and then a double blink
      s_nextBlink = now + (uint32_t)frand(2200, 6000);
    }
    if (now >= s_gazeHoldUntil && now >= s_nextWander && s_cur != EMO_THINK) {
      s_gx.t = frand(-0.55f, 0.55f);
      s_gy.t = frand(-0.25f, 0.2f) + m.gyBias;
      s_nextWander = now + (uint32_t)frand(1200, 3500);
    }
  } else if (now >= s_gazeHoldUntil) {
    s_gx.t = 0;
    s_gy.t = m.gyBias;
  }
  if (s_blink2At && now >= s_blink2At && !s_blinking) {
    s_blink2At = 0;
    faceBlink();
  }
  if (s_listening && (int32_t)(now - s_listenUntil) >= 0) s_listening = false;   // nobody refreshed it: the ring goes out by itself
  if (s_cur == EMO_THINK) {   // the eyes scan from up-left over to up-right and back, always looking up
    float ph = fmodf(s_lt, THINK_S) / THINK_S;
    s_gx.t = -0.2f - 0.75f * cosf(2 * (float)M_PI * ph);
    s_gy.t = -1.0f + 0.1f * sinf(4 * (float)M_PI * ph + 0.8f);
  }

  for (int i = 0; i < N_K; i++) s_k[i].step(dt);
  s_gx.step(dt);
  s_gy.step(dt);

  // blink envelope and the wake-up at boot
  s_blink = 0;
  if (s_blinking) {
    float e = blinkEnv(now);
    if (e < 0) {
      s_blinking = false;
    } else {
      s_blink = e;
    }
  }
  float wake = 1.0f - clampf((now - s_bootMs) / 350.0f, 0.0f, 1.0f);
  if (wake > s_blink) s_blink = wake;

  s_spin += dt * 8.0f;
  s_orbit += dt * 1.6f;
  s_lt += dt;
  if (s_cur == EMO_LAUGH) {   // laughing shakes the whole face
    s_oy = 5.0f * sinf(2 * (float)M_PI * 6 * s_lt);
    s_ox = 3.0f * sinf(2 * (float)M_PI * 3 * s_lt + 1.0f);
    s_mo = 0.78f + 0.22f * sinf(2 * (float)M_PI * 6 * s_lt + 0.6f);
  } else if (s_cur == EMO_ANGRY) {   // trembling with rage
    s_ox = 1.8f * sinf(2 * (float)M_PI * 27 * s_lt);
    s_oy = 1.2f * sinf(2 * (float)M_PI * 23 * s_lt + 1.0f);
    s_mo = 1.0f;
  } else if (s_cur == EMO_SLEEPY) {  // snoring: a faint rumble on the way in, a small bob with the breath
    float p = fmodf(s_lt / SNORE_S, 1.0f);
    s_ox = (p > 0.40f && p < 0.55f) ? 1.4f * sinf(2 * (float)M_PI * 26 * s_lt) : 0.0f;
    s_oy = 1.2f * sinf(2 * (float)M_PI * p);
    s_mo = 1.0f;
  } else if (s_cur == EMO_THINK) {   // the whole face sways while it thinks
    float ph = fmodf(s_lt, THINK_S) / THINK_S;
    s_ox = 5.0f * sinf(2 * (float)M_PI * ph + 0.6f);
    s_oy = 2.5f * sinf(4 * (float)M_PI * ph);
    s_mo = 1.0f;
  } else if (s_cur == EMO_DIZZY) {   // the head sways
    s_ox = 9.0f * sinf(2 * (float)M_PI * 0.8f * s_lt);
    s_oy = 3.0f * sinf(2 * (float)M_PI * 1.6f * s_lt);
    s_mo = 1.0f;
  } else if (s_mouthManual >= 0 || s_talking) {   // speaking: the head bobs with the loudness and sways a little, so the face moves as it talks
    float lvl = s_talking ? s_k[K_OPEN].x : s_mouthManual;
    s_speakLvl += (lvl - s_speakLvl) * clampf(dt * 10.0f, 0.0f, 1.0f);   // smoothed, so the bob does not jitter with every 66 ms update
    s_ox = 3.0f * sinf(2 * (float)M_PI * 0.7f * s_lt) + 2.0f * (s_speakLvl - 0.4f) * sinf(2 * (float)M_PI * 1.9f * s_lt);
    s_oy = -6.0f * s_speakLvl + 1.5f * sinf(2 * (float)M_PI * 1.3f * s_lt);
    s_mo = 1.0f;
  } else {
    s_speakLvl += (0.0f - s_speakLvl) * clampf(dt * 10.0f, 0.0f, 1.0f);
    s_ox = s_oy = 0;
    s_mo = 1.0f;
  }
  if (s_lt > 600.0f) s_lt -= 600.0f;
}

// ---------------------------------------------------------------- drawing into an internal-RAM band
static const int BAND_H = 40;
static const int BANDS = H / BAND_H;
static uint16_t *g_band = nullptr;
static int g_by0 = 0, g_by1 = 0;
static uint32_t g_copyUs = 0, g_fillUs = 0;
static bool g_blank[2][BANDS];

static inline uint16_t *rowp(int y) { return g_band + (y - g_by0) * W; }

// the visor background over the whole band (the face board shows the inscribed circle, the corners do not matter)
static void fillBackground() {
  for (int y = g_by0; y < g_by1; y++) {
    uint16_t *row = rowp(y);
    float dyv = y + 0.5f - 250.0f;
    int dy2 = (int)(dyv * dyv);
    const uint16_t *lut = s_bg[(y & 1) * 2];
    const uint16_t *lut1 = s_bg[(y & 1) * 2 + 1];
    for (int x = 0; x < 240; x += 2) {
      int i0 = (s_dx2[x] + dy2) >> 6, i1 = (s_dx2[x + 1] + dy2) >> 6;
      if (i0 >= BG_N) i0 = BG_N - 1;
      if (i1 >= BG_N) i1 = BG_N - 1;
      uint16_t a = lut[i0], b = lut1[i1];
      row[x] = a;
      row[x + 1] = b;
      row[479 - x] = lut1[i0];
      row[478 - x] = lut[i1];
    }
  }
}

// colour (r,g,b 0..255) over the pixel with coverage a (0..256)
static inline void blendRGB(uint16_t *p, int r, int g, int b, int a) {
  if (a <= 0) return;
  uint16_t d = *p;
  int dr = (d >> 8) & 0xF8, dg = (d >> 3) & 0xFC, db = (d << 3) & 0xF8;
  dr += ((r - dr) * a) >> 8;
  dg += ((g - dg) * a) >> 8;
  db += ((b - db) * a) >> 8;
  *p = RGB565(dr, dg, db);
}

// The preview's "paint" brush: body colour, lighter to the lower right (f from the position relative to the shape's centre),
// and a thin white rim on the lower right edge (edge = distance inside the shape's outline, px).
static inline void paintPx(uint16_t *p, const VPal &c, float f, float edge, float cov) {
  int i = (int)(f * 63.0f + 0.5f);
  int k = s_k14[i];
  int r = c.mid[0] + (((c.lit[0] - c.mid[0]) * k) >> 8), g = c.mid[1] + (((c.lit[1] - c.mid[1]) * k) >> 8), b = c.mid[2] + (((c.lit[2] - c.mid[2]) * k) >> 8);
  if (edge < 3.4f) {
    float t = clampf((edge - 3.4f) / (0.6f - 3.4f), 0.0f, 1.0f);
    int w = (int)(t * t * (3.0f - 2.0f * t) * s_k12[i]);
    r += ((255 - r) * w) >> 8;
    g += ((255 - g) * w) >> 8;
    b += ((255 - b) * w) >> 8;
  }
  blendRGB(p, r, g, b, (int)(cov * 256.0f));
}

static inline float paintF(float px, float py, float cx, float cy, float ext) {
  return clampf(0.5f + ((px - cx) * 0.45f + (py - cy) * 0.9f) / ext, 0.0f, 1.0f);
}

// The ring's pixels never move, so which pixels belong to it and their colour index are worked out once (buildRing) and a frame only blends them.
static uint8_t *s_ringIdx = nullptr;     // colour index (into s_ring) of every ring pixel, row by row, left side then right side
static uint32_t s_ringOff[H][2];         // where a row's run starts in s_ringIdx
static int16_t s_ringX0[H][2], s_ringN[H][2];   // first x and length of the run (pixels that are too faint to see are left out)

static void buildRing() {
  const int R_OUT = RING_R0 + RING_N / 4 - 1;   // 244
  for (int pass = 0; pass < 2; pass++) {
    uint32_t total = 0;
    for (int y = 0; y < H; y++) {
      float dy = y + 0.5f - 240.0f;
      float o2 = (float)(R_OUT * R_OUT) - dy * dy, i2 = (float)(RING_R0 * RING_R0) - dy * dy;
      for (int side = 0; side < 2; side++) {
        s_ringN[y][side] = 0;
        s_ringX0[y][side] = 0;
        s_ringOff[y][side] = total;
        if (o2 <= 0) continue;
        int xo = (int)sqrtf(o2), xi = i2 > 0 ? (int)sqrtf(i2) : 0;
        int first = -1, last = -1;
        // ascending x: the left side runs from the rim inwards, the right side from the middle outwards
        int d0 = side ? xi : xo, d1 = side ? xo : xi, step = side ? 1 : -1;
        for (int d = d0; side ? d <= d1 : d >= d1; d += step) {
          int x = side ? 240 + d : 239 - d;
          if (x < 0 || x >= W) continue;
          float dx = x + 0.5f - 240.0f;
          int idx = (int)((sqrtf(dx * dx + dy * dy) - RING_R0) * 4.0f);
          if (idx < 0 || idx >= RING_N || s_ring[idx][3] < 4) continue;
          if (first < 0) first = x;
          last = x;
        }
        if (first < 0) continue;
        s_ringX0[y][side] = (int16_t)first;
        s_ringN[y][side] = (int16_t)(last - first + 1);
        for (int x = first; x <= last; x++) {
          float dx = x + 0.5f - 240.0f;
          int idx = (int)((sqrtf(dx * dx + dy * dy) - RING_R0) * 4.0f);
          if (pass == 1) s_ringIdx[total] = (uint8_t)(idx < 0 ? 0 : (idx >= RING_N ? RING_N - 1 : idx));
          total++;
        }
      }
    }
    if (pass == 0) {
      s_ringIdx = (uint8_t *)heap_caps_malloc(total ? total : 1, MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
      if (!s_ringIdx) s_ringIdx = (uint8_t *)heap_caps_malloc(total ? total : 1, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
      if (!s_ringIdx) return;
    }
  }
}

// the listening ring for the rows of the current band; level 0..256 is the pulse
static void drawRing(int level) {
  if (!s_ringIdx) return;
  for (int y = g_by0; y < g_by1; y++) {
    uint16_t *row = rowp(y);
    for (int side = 0; side < 2; side++) {
      int n = s_ringN[y][side];
      if (!n) continue;
      const uint8_t *ip = s_ringIdx + s_ringOff[y][side];
      uint16_t *p = row + s_ringX0[y][side];
      for (int i = 0; i < n; i++) {
        const uint8_t *e = s_ring[ip[i]];
        blendRGB(p + i, e[0], e[1], e[2], (e[3] * level) >> 8);
      }
    }
  }
}

// Draw sprite `id` with its anchor at (cx, cy), scaled by (sx, sy), over the current band.
static void blit(int id, float cx, float cy, float sx, float sy, int galpha = 256) {
  const SpriteInfo &s = SPRITE_TABLE[id];
  int dw = (int)(s.w * sx + 0.5f), dh = (int)(s.h * sy + 0.5f);
  if (dw < 1 || dh < 1) return;
  int x0 = (int)floorf(cx + s.ox * sx + 0.5f), y0 = (int)floorf(cy + s.oy * sy + 0.5f);
  int ya = y0 > g_by0 ? y0 : g_by0, yb = y0 + dh < g_by1 ? y0 + dh : g_by1;
  int xa = x0 > 0 ? x0 : 0, xb = x0 + dw < W ? x0 + dw : W;
  if (ya >= yb || xa >= xb) return;
  const uint8_t *base = g_blob + s.off;
  const uint16_t *rgb = (const uint16_t *)base;
  const uint8_t *alp = base + (size_t)s.w * s.h * 2;
  static int16_t xmap[480];
  int n = xb - xa;
  if (n > 480) return;
  for (int i = 0; i < n; i++) xmap[i] = (int16_t)(((xa + i - x0) * s.w) / dw);
  for (int y = ya; y < yb; y++) {
    int sy_ = ((y - y0) * s.h) / dh;
    const uint16_t *srow = rgb + sy_ * s.w;
    const uint8_t *arow = alp + sy_ * s.w;
    uint16_t *drow = rowp(y) + xa;
    for (int i = 0; i < n; i++) {
      int k = xmap[i];
      uint16_t sc = srow[k];
      int a = arow[k];
      if (!(a | sc)) continue;
      if (galpha < 256) {   // fade the whole sprite
        a = (a * galpha) >> 8;
        sc = (uint16_t)(((((sc >> 11) * galpha) >> 8) << 11) | (((((sc >> 5) & 63) * galpha) >> 8) << 5) | (((sc & 31) * galpha) >> 8));
      }
      if (a == 255) {
        drow[i] = sc;
        continue;
      }
      uint16_t d = drow[i];
      int ia = 256 - a;
      int dr = (((d >> 11) * ia) >> 8) + (sc >> 11);
      int dg = ((((d >> 5) & 63) * ia) >> 8) + ((sc >> 5) & 63);
      int db = (((d & 31) * ia) >> 8) + (sc & 31);
      if (dr > 31) dr = 31;
      if (dg > 63) dg = 63;
      if (db > 31) db = 31;
      drow[i] = (uint16_t)((dr << 11) | (dg << 5) | db);
    }
  }
}

// an eye sprite and, for ring eyes, its glint, which moves a little further than the eye with the gaze (never out of the dark inside)
static void drawEye(int id, float cx, float cy, float sx, float sy, float gx, float gy) {
  blit(id, cx, cy, sx, sy);
  const GlintInfo &g = GLINT_TABLE[id];
  if (g.spr >= 0) {
    float par = fminf(g.par, 4.0f);
    blit(g.spr, cx + g.dx * sx + par * gx, cy + g.dy * sy + par * gy, sx, sy);
  }
}

// soft blush blob (the preview's blush(): gaussian of radius 28, colour 255 120 168)
static uint8_t s_cheekLut[320];
static bool s_cheekInit = false;
static void drawCheek(float ccx, float ccy, float strength) {
  if (strength < 0.02f) return;
  if (!s_cheekInit) {
    for (int i = 0; i < 320; i++) s_cheekLut[i] = (uint8_t)(255.0f * expf(-(i * 16.0f) / (28.0f * 28.0f)));
    s_cheekInit = true;
  }
  int x0 = (int)(ccx - 70), x1 = (int)(ccx + 70), y0 = (int)(ccy - 70), y1 = (int)(ccy + 70);
  if (x0 < 0) x0 = 0;
  if (x1 > W - 1) x1 = W - 1;
  if (y0 < g_by0) y0 = g_by0;
  if (y1 > g_by1 - 1) y1 = g_by1 - 1;
  int gain = (int)(strength * 256.0f);
  for (int y = y0; y <= y1; y++) {
    uint16_t *row = rowp(y);
    float dy = y + 0.5f - ccy;
    for (int x = x0; x <= x1; x++) {
      float dx = x + 0.5f - ccx;
      int idx = (int)((dx * dx + dy * dy) * (1.0f / 16.0f));
      if (idx >= 320) continue;
      int a = (s_cheekLut[idx] * gain) >> 8;
      if (a > 0) blendRGB(row + x, 255, 120, 168, a);
    }
  }
}

// Solid mouth like the inspiration: crescent (flat edge on one side, curved on the other) or a wavy line.
// K > 0 smile, K < 0 frown; th is the half thickness at the ends and grows towards the middle with |K|.
static void drawCrescent(float mx, float my, float hw, float K, float thEnd, int pal, bool wavy) {
  float thMax = wavy ? thEnd : thEnd + fabsf(K) * 0.5f;
  float ext = wavy ? 7.0f : fabsf(K);
  int x0 = (int)(mx - hw - thMax - 2), x1 = (int)(mx + hw + thMax + 2);
  int y0 = (int)(my - ext - thMax - 2), y1 = (int)(my + ext + thMax + 2);
  if (K > 0 && !wavy) y0 = (int)(my - thMax - 2);   // the curve runs from the ends (at my) down by K
  if (K < 0 && !wavy) y1 = (int)(my + thMax + 2);
  if (x0 < 0) x0 = 0;
  if (x1 > W - 1) x1 = W - 1;
  if (y0 < g_by0) y0 = g_by0;
  if (y1 > g_by1 - 1) y1 = g_by1 - 1;
  const VPal &c = PALS[pal];
  for (int y = y0; y <= y1; y++) {
    uint16_t *row = rowp(y);
    float py = y + 0.5f;
    for (int x = x0; x <= x1; x++) {
      float px = x + 0.5f;
      float xc = clampf(px, mx - hw, mx + hw), u = (xc - mx) / hw, q = 1.0f - u * u;
      float fy = wavy ? my + K * sinf(u * 7.0f) : my + K * q;
      float th = wavy ? thEnd : thEnd + fabsf(K) * 0.5f * q;
      float dxe = px - xc, dye = py - fy;
      float d = sqrtf(dxe * dxe + dye * dye);
      float cov = clampf(0.5f - (d - th), 0.0f, 1.0f);
      if (cov <= 0) continue;
      paintPx(row + x, c, paintF(px, py, mx, my, 40.0f), th - d, cov);
    }
  }
}

// round open mouth (surprised, talking): the mouth's colour as a ring, a dark inside
static void drawMouthO(float mx, float my, int pal, bool surprised, float open) {
  float rx = 16.0f + 5.0f * (1.0f - open), ry = 6.0f + open * 21.0f;
  float cyo = my + (ry - 23.0f) * 0.45f + (surprised ? 0.0f : 6.0f);
  const float RW = 6.5f;
  int x0 = (int)(mx - rx - 4), x1 = (int)(mx + rx + 4), y0 = (int)(cyo - ry - 4), y1 = (int)(cyo + ry + 4);
  if (x0 < 0) x0 = 0;
  if (x1 > W - 1) x1 = W - 1;
  if (y0 < g_by0) y0 = g_by0;
  if (y1 > g_by1 - 1) y1 = g_by1 - 1;
  const VPal &c = PALS[pal];
  float mn = fminf(rx, ry);
  for (int y = y0; y <= y1; y++) {
    uint16_t *row = rowp(y);
    float py = y + 0.5f, uy = (py - cyo) / ry;
    for (int x = x0; x <= x1; x++) {
      float px = x + 0.5f, ux = (px - mx) / rx;
      float d = (sqrtf(ux * ux + uy * uy) - 1.0f) * mn;   // < 0 inside
      float outer = clampf(0.5f - d, 0.0f, 1.0f);
      if (outer <= 0) continue;
      float ins = clampf(-d - RW + 0.5f, 0.0f, 1.0f) * outer;
      if (outer - ins > 0) paintPx(row + x, c, paintF(px, py, mx, cyo, 50.0f), -d, outer - ins);
      if (ins > 0) blendRGB(row + x, 20, 12, 34, (int)(ins * 256.0f));
    }
  }
}

// wide open laughing mouth: flat top, ring in gold, dark inside, a tongue. Same shape as the preview at rx = ry = 58.
static void drawMouthD(float mx, float topY, float rx, float ry) {
  int x0 = (int)(mx - rx - 4), x1 = (int)(mx + rx + 4), y0 = (int)(topY - 3), y1 = (int)(topY + ry + 4);
  if (x0 < 0) x0 = 0;
  if (x1 > W - 1) x1 = W - 1;
  if (y0 < g_by0) y0 = g_by0;
  if (y1 > g_by1 - 1) y1 = g_by1 - 1;
  const VPal &c = PALS[P_GOLD], &tg = PALS[P_TONGUE];
  float mn = fminf(rx, ry), k = ry / 58.0f;
  float tcy = topY + 52.0f * k, trx = 36.0f * k, try_ = 26.0f * k;
  for (int y = y0; y <= y1; y++) {
    uint16_t *row = rowp(y);
    float py = y + 0.5f, uy = (py - topY) / ry, ty = (py - tcy) / try_;
    for (int x = x0; x <= x1; x++) {
      float px = x + 0.5f, ux = (px - mx) / rx;
      float d = fmaxf((sqrtf(ux * ux + uy * uy) - 1.0f) * mn, topY - py);   // < 0 inside the D
      float outer = clampf(0.5f - d, 0.0f, 1.0f);
      if (outer <= 0) continue;
      float ins = clampf(-d - 7.0f + 0.5f, 0.0f, 1.0f) * outer;
      if (outer - ins > 0) paintPx(row + x, c, paintF(px, py, mx, topY, 70.0f), -d, outer - ins);
      if (ins > 0) {
        blendRGB(row + x, 58, 10, 34, (int)(ins * 256.0f));
        float tx = (px - mx) / trx;
        float td = (sqrtf(tx * tx + ty * ty) - 1.0f) * try_;
        float tc = clampf(0.5f - td, 0.0f, 1.0f) * ins;
        if (tc > 0) paintPx(row + x, tg, paintF(px, py, mx, topY + 50.0f * k, 40.0f), 9.0f, tc);
      }
    }
  }
}

// Filled mouth in the colour of the eyes: no outline, softly rounded corners. Flat-ish top (the upper lip stays put), curved bottom
// (the jaw drops). The snoring mouth.
static void drawMouthFill(float mx, float topY, float rx, float ry, int pal) {
  int x0 = (int)(mx - rx - 4), x1 = (int)(mx + rx + 4), y0 = (int)(topY - 4), y1 = (int)(topY + ry + 6);
  if (x0 < 0) x0 = 0;
  if (x1 > W - 1) x1 = W - 1;
  if (y0 < g_by0) y0 = g_by0;
  if (y1 > g_by1 - 1) y1 = g_by1 - 1;
  const VPal &c = PALS[pal];
  const float K = 4.0f;                              // corner rounding, px
  float mn = fminf(rx, ry), cy_ = topY;
  for (int y = y0; y <= y1; y++) {
    uint16_t *row = rowp(y);
    float py = y + 0.5f;
    float uy = (py - cy_) / ry;
    for (int x = x0; x <= x1; x++) {
      float px = x + 0.5f;
      float ux = (px - mx) / rx;
      float de = (sqrtf(ux * ux + uy * uy) - 1.0f) * mn;   // > 0 outside the ellipse
      float dt = topY - py;                                 // > 0 above the top edge
      float h = fmaxf(K - fabsf(de - dt), 0.0f) / K;
      float d = fmaxf(de, dt) + h * h * K * 0.25f;          // smooth intersection: rounded corners
      float cov = clampf(0.5f - d, 0.0f, 1.0f);
      if (cov > 0.0f) paintPx(row + x, c, paintF(px, py, mx, topY + ry * 0.5f, 30.0f), -d, cov);
    }
  }
}

// One snore, 3.4 s: the jaw sags open as it breathes in, opens wide with a quick lip flutter at the snore itself,
// closes slowly on the breath out, then rests nearly shut.
static void drawMouthSnore(float mx, float my) {
  float p = fmodf(s_lt / SNORE_S, 1.0f), rx, ry;
  if (p < 0.40f) {                               // breathing in
    float g = p / 0.40f;
    g = g * g * (3 - 2 * g);
    rx = 13 + 8 * g;
    ry = 2.5f + 10 * g;
  } else if (p < 0.55f) {                        // the snore: widest, the lower lip flutters
    float g = (p - 0.40f) / 0.15f;
    float peak = sinf(g * (float)M_PI);
    rx = 21 + 5 * peak;
    ry = 12.5f + 4.5f * peak;
    ry *= 1 + 0.10f * sinf(2 * (float)M_PI * 24 * s_lt) * peak;
  } else if (p < 0.90f) {                        // breathing out, the jaw comes back up
    float g = (p - 0.55f) / 0.35f;
    g = g * g * (3 - 2 * g);
    rx = 21 - 8 * g;
    ry = 12.5f - 10 * g;
  } else {
    rx = 13;
    ry = 2.5f;
  }
  drawMouthFill(mx, my - 4, rx, ry, EMOS[s_cur].pal);   // same lilac as the eyes
}

// ---------------------------------------------------------------- one frame
void faceTimings(float *fillMs, float *copyMs) {
  *fillMs = g_fillUs / 1000.0f;
  *copyMs = g_copyUs / 1000.0f;
}

void faceRender(uint16_t *fb, int bufIndex) {
  g_copyUs = 0;
  g_fillUs = 0;
  if (!g_band) g_band = (uint16_t *)heap_caps_malloc(W * BAND_H * sizeof(uint16_t), MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
  if (!g_band) return;

  const Emo &m = EMOS[s_cur];
  float gx = s_gx.x, gy = s_gy.x, blink = s_blink;
  float gap = s_k[K_GAP].x;
  float dyK = s_k[K_DY].x;
  float ey = EYE_Y0 + dyK + gy * 14 + s_oy;
  float cxL = 240 - gap + gx * 20 + s_ox, cxR = 240 + gap + gx * 20 + s_ox;
  float breathAmp = (s_cur == EMO_SLEEPY) ? 0.03f : 0.012f;
  float breath = sinf(2 * (float)M_PI * s_lt / (s_cur == EMO_SLEEPY ? 4.6f : 3.8f));
  float sxB = 1 + breathAmp * breath, syB = 1 + 1.5f * breathAmp * breath;
  float sxL = (1 + 0.07f * gx) * (1 + 0.10f * blink) * sxB, sxR = (1 - 0.10f * gx) * (1 + 0.10f * blink) * sxB, sy = (1 - 0.93f * blink) * syB;
  if (m.eyeL == SPR_HEART_PINK) {   // heartbeat
    float hb = 1 + 0.09f * powf(fmaxf(0.0f, sinf(2 * (float)M_PI * 1.25f * s_lt)), 3.0f);
    sxL *= hb;
    sxR *= hb;
    sy *= hb;
  }
  float mx = 240 + gx * 7 + s_ox, my = s_k[K_MY].x + gy * 6 + s_oy;
  bool talking = s_talking || s_mouthManual >= 0;
  float open = clampf(s_k[K_OPEN].x, 0.0f, 1.0f);
  bool propsTop = (m.props & (PR_STARS | PR_ZZZ)) != 0;
  int top = propsTop ? 30 : 70, bottom = (m.props & PR_HAND) ? 480 : 410;
  bool ringOn = s_listening;
  int ringLevel = (int)(256.0f * (0.72f + 0.28f * sinf(2 * (float)M_PI * s_lt / 2.4f)));

  for (int band = 0; band < BANDS; band++) {
    g_by0 = band * BAND_H;
    g_by1 = g_by0 + BAND_H;
    bool content = ringOn || (g_by1 > top && g_by0 <= bottom);
    if (!content && g_blank[bufIndex][band]) continue;

    uint32_t tf0 = micros();
    fillBackground();
    g_fillUs += micros() - tf0;

    if (content) {
      // blush, only on the emotional faces
      if (s_k[K_CHEEK].x > 0.02f) {
        drawCheek(240 - m.cheekDx + gx * 8 + s_ox, m.cheekY + gy * 5 + s_oy, s_k[K_CHEEK].x);
        drawCheek(240 + m.cheekDx + gx * 8 + s_ox, m.cheekY + gy * 5 + s_oy, s_k[K_CHEEK].x);
      }
      // the tongue hangs behind the mouth line
      if (m.props & PR_TONGUE) blit(SPR_TONGUE, mx + 14, my + 22, 1, 1);
      // mouth
      if (talking || m.mouth == M_O) {
        drawMouthO(mx, my, m.pal, m.mouth == M_O, talking ? open : fmaxf(open, 0.05f));
      } else if (m.mouth == M_D) {
        drawMouthD(mx, my, 58.0f * (0.72f + 0.28f * s_mo), 58.0f * (0.55f + 0.45f * s_mo));
      } else if (m.mouth == M_SNORE) {
        drawMouthSnore(mx, my);
      } else {
        drawCrescent(mx, my, s_k[K_MW].x, s_k[K_MK].x, s_k[K_MTH].x, m.pal, m.mouth == M_WAVY);
      }

      // eyes
      if (m.kind == EK_SHADES) {
        blit(SPR_SHADES, 240 + gx * 10 + s_ox, EYE_Y0 + gy * 8 + s_oy, 1, 1);
      } else if (m.kind == EK_SPIRAL) {
        int f = ((int)s_spin) % 6;
        blit(SPR_SPIRAL_0 + f, cxL, ey, sxL, sy);
        blit(SPR_SPIRAL_0 + (6 - f) % 6, cxR, ey, sxR, sy);   // counter-rotating
      } else {
        if (m.eyeL >= 0) drawEye(m.eyeL, cxL, ey, sxL, sy, gx, gy);
        if (m.eyeR >= 0) drawEye(m.eyeR, cxR, ey, sxR, sy, gx, gy);
      }

      // brows
      if (s_k[K_BROWA].x > 0.02f && m.browL >= 0 && m.kind != EK_SHADES) {
        int al = (int)(clampf(s_k[K_BROWA].x, 0.0f, 1.0f) * 256.0f);
        float by = EYE_Y0 + dyK + gy * 8 + s_oy, byL = by, byR = by;
        if (s_cur == EMO_THINK) {   // the lowered brow and the raised brow trade places a little
          float sw = sinf(2 * (float)M_PI * fmodf(s_lt, THINK_S) / THINK_S);
          byL += 7.0f * sw;
          byR -= 7.0f * sw;
        }
        blit(m.browL, 240 - gap + gx * 10 + s_ox, byL, 1, 1, al);
        blit(m.browR, 240 + gap + gx * 10 + s_ox, byR, 1, 1, al);
      }

      // props
      if (m.props & PR_TEAR) {   // a tear swells, rolls down and fades, again and again
        float q = fmodf(s_lt * 0.42f, 1.0f);
        float al = q < 0.12f ? q / 0.12f : (q > 0.7f ? (1 - q) / 0.3f : 1.0f);
        float sc = 0.55f + 0.45f * clampf(q * 2.5f, 0.0f, 1.0f);
        blit(SPR_TEAR, cxL - 22, ey + 80 + q * q * 84, sc, sc * (1 + 0.4f * q), (int)(al * 256));
      }
      if (m.props & PR_ZZZ) {    // zzz leave one after another, locked to the snore, spaced so they never touch
        float p = fmodf(s_lt / SNORE_S, 1.0f);
        for (int k = 0; k < 3; k++) {
          float a = fmodf(p - (0.40f + k * 0.17f) + 2.0f, 1.0f) / 0.55f;   // 0..1 over the life of this Z, >= 1: not alive
          if (a >= 1.0f) continue;
          float al = a < 0.15f ? a / 0.15f : (a > 0.7f ? (1 - a) / 0.3f : 1.0f);
          float sc = 0.7f + 0.7f * a;
          blit(SPR_Z, 330 + a * 92 + 4 * sinf(a * 7 + k * 2), 150 - a * 106, sc, sc, (int)(al * 256));
        }
      }
      if (m.props & PR_STARS) {
        static const float AN[3] = {0.3f, 2.4f, 4.5f};
        static const int SID[3] = {SPR_STAR_A, SPR_STAR_B, SPR_STAR_C};
        for (int k = 0; k < 3; k++) {
          float an = AN[k] + s_orbit;
          float sc = 1 + 0.25f * sinf(an);
          blit(SID[k], 240 + 120 * cosf(an) + s_ox, 88 + 20 * sinf(an) + s_oy, sc, sc);
        }
      }
      if (m.props & PR_HAND) {   // the finger on the chin taps twice per cycle: it lifts away and comes back
        float ph = fmodf(s_lt, THINK_S) / THINK_S;
        float tap = 7.0f * fmaxf(0.0f, sinf(4 * (float)M_PI * ph));
        blit(SPR_HAND_CHIN, 240 + 0.7f * s_ox, 340 + 0.7f * s_oy - tap, 1, 1);
      }
      if (m.spkMask && s_k[K_SPARK].x > 0.05f) {
        float sp = clampf(s_k[K_SPARK].x, 0.0f, 1.3f);
        float tl = sp * (0.75f + 0.25f * sinf(2 * (float)M_PI * 1.7f * s_lt)) * m.spkS, tr = sp * (0.75f + 0.25f * sinf(2 * (float)M_PI * 1.7f * s_lt + 1.9f)) * m.spkS;
        if (m.spkMask & 1) blit(SPR_SPARKLE, cxL + m.spkDx, ey + m.spkDy, tl, tl);
        if (m.spkMask & 2) blit(SPR_SPARKLE, cxR + m.spkDx, ey + m.spkDy, tr, tr);
      }
    }
    if (ringOn) drawRing(ringLevel);
    g_blank[bufIndex][band] = !content;

    uint32_t tc0 = micros();
    memcpy(fb + g_by0 * W, g_band, (size_t)BAND_H * W * sizeof(uint16_t));
    g_copyUs += micros() - tc0;
  }
}
