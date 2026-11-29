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
static const float EYE_Y0 = 204.0f;

#define RGB565(r, g, b) ((uint16_t)((((r) & 0xF8) << 8) | (((g) & 0xFC) << 3) | ((b) >> 3)))

// ---------------------------------------------------------------- palettes (for the tubes: mouth, brows)
struct Pal {
  uint8_t top[3], bot[3], rim[3];
};
enum { P_CYAN, P_MINT, P_PINK, P_BLUE, P_RED, P_LILAC, P_CORAL, P_GOLD, P_COUNT };
static const Pal PALS[P_COUNT] = {
    {{175, 246, 255}, {30, 132, 236}, {150, 232, 255}},   // cyan
    {{195, 255, 240}, {34, 196, 214}, {160, 255, 235}},   // mint
    {{255, 176, 206}, {232, 48, 120}, {255, 190, 222}},   // pink
    {{150, 196, 255}, {30, 62, 192}, {150, 190, 255}},    // blue
    {{255, 128, 104}, {206, 14, 22}, {255, 110, 92}},      // red
    {{205, 186, 255}, {86, 64, 196}, {200, 180, 255}},    // lilac
    {{255, 176, 186}, {244, 84, 120}, {255, 190, 205}},   // coral
    {{255, 238, 150}, {255, 170, 40}, {255, 230, 160}},   // gold
};

struct Tube {
  uint8_t r[32], g[32], b[32];
};
static Tube s_tube[P_COUNT];

static void buildTubes() {
  float L[3] = {-0.45f, -0.60f, 0.66f};
  float ln = sqrtf(L[0] * L[0] + L[1] * L[1] + L[2] * L[2]);
  for (int i = 0; i < 3; i++) L[i] /= ln;
  float Hh[3] = {L[0], L[1], L[2] + 1.0f};
  float hn = sqrtf(Hh[0] * Hh[0] + Hh[1] * Hh[1] + Hh[2] * Hh[2]);
  for (int i = 0; i < 3; i++) Hh[i] /= hn;
  for (int p = 0; p < P_COUNT; p++) {
    for (int i = 0; i < 32; i++) {
      float sg = -1.0f + 2.0f * (i + 0.5f) / 32.0f;
      float nz = sqrtf(fmaxf(1.0f - sg * sg, 0.02f));
      float diff = fmaxf(sg * L[1] + nz * L[2], 0.0f);
      float spec = fmaxf(sg * Hh[1] + nz * Hh[2], 0.0f);
      float v = (sg + 1.0f) * 0.5f;
      float s70 = powf(spec, 70.0f), s12 = powf(spec, 12.0f) * 0.16f, rimk = powf(1.0f - nz, 3.0f) * 0.5f;
      float out[3];
      for (int c = 0; c < 3; c++) {
        float col = (PALS[p].top[c] * (1 - v) + PALS[p].bot[c] * v) / 255.0f;
        out[c] = col * (0.50f + 0.70f * diff) + col * 0.35f * powf(nz, 0.6f) + s70 + s12 + rimk * PALS[p].rim[c] / 255.0f;
      }
      s_tube[p].r[i] = (uint8_t)(fminf(out[0], 1.0f) * 255);
      s_tube[p].g[i] = (uint8_t)(fminf(out[1], 1.0f) * 255);
      s_tube[p].b[i] = (uint8_t)(fminf(out[2], 1.0f) * 255);
    }
  }
}

// ---------------------------------------------------------------- the faces
enum MouthKind { M_SMILE, M_WAVY, M_O, M_D, M_GRUMP, M_SNORE };
enum { PR_TEAR = 1, PR_ZZZ = 2, PR_STARS = 4, PR_SPARKLE = 8, PR_TONGUE = 16, PR_JOY = 32, PR_SMOKE = 64 };
enum EyeKind { EK_SPRITES, EK_SPIRAL, EK_SHADES };

struct Emo {
  const char *name;
  uint8_t pal;
  int16_t eyeL, eyeR;
  uint8_t kind;
  float dy, gap, curve, mw, open, browA, browDy, browRot, cheek, sparkle, gyBias;
  uint8_t mouth, props;
};

static const Emo EMOS[EMO_COUNT] = {
    //  name        pal      eyeL             eyeR             kind        dy   gap  curve  mw  open browA browDy browRot cheek spark gyB mouth    props
    {"neutral",   P_CYAN, SPR_PILL_CYAN,   SPR_PILL_CYAN,   EK_SPRITES, 0,   100, 0.35f, 34, 0.0f, 0.0f, 0,   0,   0.0f, 0.0f, 0.0f,  M_SMILE, 0},
    {"happy",     P_MINT, SPR_ARCH_MINT,   SPR_ARCH_MINT,   EK_SPRITES, -4,  100, 1.00f, 44, 0.0f, 0.0f, 0,   0,   0.0f, 1.0f, 0.0f,  M_SMILE, PR_SPARKLE},
    {"love",      P_PINK, SPR_HEART_PINK,  SPR_HEART_PINK,  EK_SPRITES, 0,   100, 0.90f, 36, 0.0f, 0.0f, 0,   0,   1.0f, 1.0f, 0.0f,  M_SMILE, PR_SPARKLE},
    {"surprised", P_CYAN, SPR_PILL_WOW,    SPR_PILL_WOW,    EK_SPRITES, -6,  104, 0.00f, 22, 0.8f, 1.0f, -14, 0,   0.0f, 0.0f, 0.0f,  M_O,     0},
    {"sad",       P_BLUE, SPR_PILL_BLUE_L, SPR_PILL_BLUE_R, EK_SPRITES, 10,  100, -0.8f, 30, 0.0f, 1.0f, 4,   -16, 0.0f, 0.0f, 0.25f, M_SMILE, PR_TEAR},
    {"angry",     P_RED,  SPR_PILL_RED_L,  SPR_PILL_RED_R,  EK_SPRITES, 4,   100, -0.5f, 30, 0.0f, 1.0f, 10,  20,  0.0f, 0.0f, 0.0f,  M_GRUMP, PR_SMOKE},
    {"sleepy",    P_LILAC, SPR_ARCH_DOWN_LILAC, SPR_ARCH_DOWN_LILAC, EK_SPRITES, 8,   100, 0.10f, 26, 0.0f, 0.0f, 0,   0,   0.0f, 0.0f, 0.0f,  M_SNORE, PR_ZZZ},
    {"dizzy",     P_CYAN, SPR_SPIRAL_0,    SPR_SPIRAL_0,    EK_SPIRAL,  0,   104, -0.25f, 40, 0.0f, 0.0f, 0,   0,   0.0f, 0.0f, 0.0f,  M_WAVY,  PR_STARS | PR_TONGUE},
    {"wink",      P_MINT, SPR_PILL_MINT,   SPR_ARCH_MINT,   EK_SPRITES, 0,   100, 0.90f, 40, 0.0f, 0.0f, 0,   0,   0.8f, 0.8f, 0.0f,  M_SMILE, PR_SPARKLE},
    {"cool",      P_CYAN, -1,              -1,              EK_SHADES,  0,   100, 0.60f, 34, 0.0f, 0.0f, 0,   0,   0.0f, 0.0f, 0.0f,  M_SMILE, 0},
    {"laugh",     P_GOLD, SPR_CHEV_L,      SPR_CHEV_R,      EK_SPRITES, 0,   100, 0.00f, 30, 0.0f, 0.0f, 0,   0,   0.0f, 0.0f, 0.0f,  M_D,     PR_JOY},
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

enum { K_DY, K_GAP, K_CURVE, K_MW, K_OPEN, K_BROWA, K_BROWDY, K_BROWROT, K_CHEEK, K_SPARK, N_K };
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
static float s_mouthManual = -1, s_talkPhase = 0, s_spin = 0, s_orbit = 0, s_lt = 0;
static float s_ox = 0, s_oy = 0, s_mo = 1.0f, s_joy = 0.0f;
static const float SNORE_S = 3.4f;   // length of one snore, seconds

static float frand(float lo, float hi) { return lo + (hi - lo) * (float)(esp_random() & 0xFFFF) / 65535.0f; }
static float clampf(float v, float lo, float hi) { return v < lo ? lo : (v > hi ? hi : v); }

static void applyTargets(int e) {
  const Emo &m = EMOS[e];
  s_k[K_DY].t = m.dy;
  s_k[K_GAP].t = m.gap;
  s_k[K_CURVE].t = m.curve;
  s_k[K_MW].t = m.mw;
  s_k[K_OPEN].t = m.open;
  s_k[K_BROWA].t = m.browA;
  s_k[K_BROWDY].t = m.browDy;
  s_k[K_BROWROT].t = m.browRot;
  s_k[K_CHEEK].t = m.cheek;
  s_k[K_SPARK].t = m.sparkle;
}

void faceBegin() {
  size_t n = (size_t)(g_blob_flash_end - g_blob_flash);
  uint8_t *copy = (uint8_t *)heap_caps_malloc(n, MALLOC_CAP_SPIRAM | MALLOC_CAP_8BIT);
  if (copy) {
    memcpy(copy, g_blob_flash, n);
    g_blob = copy;
  }
  buildTubes();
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
    if (now >= s_gazeHoldUntil && now >= s_nextWander) {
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
    s_joy += dt * 1.5f;
    if (s_joy >= 1.0f) s_joy -= 1.0f;
  } else if (s_cur == EMO_ANGRY) {   // trembling with rage
    s_ox = 1.8f * sinf(2 * (float)M_PI * 27 * s_lt);
    s_oy = 1.2f * sinf(2 * (float)M_PI * 23 * s_lt + 1.0f);
    s_mo = 1.0f;
  } else if (s_cur == EMO_SLEEPY) {  // snoring: a faint rumble on the way in, a small bob with the breath
    float p = fmodf(s_lt / SNORE_S, 1.0f);
    s_ox = (p > 0.40f && p < 0.55f) ? 1.4f * sinf(2 * (float)M_PI * 26 * s_lt) : 0.0f;
    s_oy = 1.2f * sinf(2 * (float)M_PI * p);
    s_mo = 1.0f;
  } else if (s_cur == EMO_DIZZY) {   // the head sways
    s_ox = 9.0f * sinf(2 * (float)M_PI * 0.8f * s_lt);
    s_oy = 3.0f * sinf(2 * (float)M_PI * 1.6f * s_lt);
    s_mo = 1.0f;
  } else {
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
  static int16_t xmap[400];
  int n = xb - xa;
  if (n > 400) return;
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

// soft blush blob
static uint8_t s_cheekLut[320];
static bool s_cheekInit = false;
static void drawCheek(float ccx, float ccy, float strength) {
  if (strength < 0.02f) return;
  if (!s_cheekInit) {
    for (int i = 0; i < 320; i++) s_cheekLut[i] = (uint8_t)(255.0f * expf(-(i * 16.0f) / (30.0f * 30.0f)));
    s_cheekInit = true;
  }
  int x0 = (int)(ccx - 70), x1 = (int)(ccx + 70), y0 = (int)(ccy - 70), y1 = (int)(ccy + 70);
  if (x0 < 0) x0 = 0;
  if (x1 > W - 1) x1 = W - 1;
  if (y0 < g_by0) y0 = g_by0;
  if (y1 > g_by1 - 1) y1 = g_by1 - 1;
  int gain = (int)(strength * 0.62f * 256.0f);
  for (int y = y0; y <= y1; y++) {
    uint16_t *row = rowp(y);
    float dy = y + 0.5f - ccy;
    for (int x = x0; x <= x1; x++) {
      float dx = x + 0.5f - ccx;
      int idx = (int)((dx * dx + dy * dy) * (1.0f / 16.0f));
      if (idx >= 320) continue;
      int a = (s_cheekLut[idx] * gain) >> 8;
      if (a > 0) blendRGB(row + x, 255, 118, 158, a);
    }
  }
}

// thin glass tube along a segment (brows)
static void drawTubeSeg(float xa, float ya, float xb, float yb, float halfw, const Tube &tb, float alpha) {
  int x0 = (int)(fminf(xa, xb) - halfw - 2), x1 = (int)(fmaxf(xa, xb) + halfw + 2);
  int y0 = (int)(fminf(ya, yb) - halfw - 2), y1 = (int)(fmaxf(ya, yb) + halfw + 2);
  if (x0 < 0) x0 = 0;
  if (x1 > W - 1) x1 = W - 1;
  if (y0 < g_by0) y0 = g_by0;
  if (y1 > g_by1 - 1) y1 = g_by1 - 1;
  float vx = xb - xa, vy = yb - ya, vv = vx * vx + vy * vy + 1e-6f;
  for (int y = y0; y <= y1; y++) {
    uint16_t *row = rowp(y);
    for (int x = x0; x <= x1; x++) {
      float px = x + 0.5f, py = y + 0.5f;
      float t = clampf(((px - xa) * vx + (py - ya) * vy) / vv, 0.0f, 1.0f);
      float dx = px - (xa + t * vx), dy = py - (ya + t * vy);
      float d = sqrtf(dx * dx + dy * dy);
      float cov = clampf(halfw + 0.5f - d, 0.0f, 1.0f);
      if (cov <= 0) continue;
      int idx = (int)((clampf(dy / halfw, -1.0f, 1.0f) + 1.0f) * 15.5f);
      blendRGB(row + x, tb.r[idx], tb.g[idx], tb.b[idx], (int)(cov * alpha * 256));
    }
  }
}

// smile / frown / wavy line as a glass tube
static void drawMouthLine(float mx, float my, float mw, float curve, bool wavy) {
  const float HW = 4.2f;   // same stroke as the brows
  int x0 = (int)(mx - mw - 6), x1 = (int)(mx + mw + 6);
  if (x0 < 0) x0 = 0;
  if (x1 > W - 1) x1 = W - 1;
  static float colF[220];
  int n = x1 - x0 + 1;
  if (n > 220 || n < 1) return;
  for (int i = 0; i < n; i++) {
    float xc = clampf(x0 + i + 0.5f, mx - mw, mx + mw), u = (xc - mx) / mw;
    colF[i] = wavy ? my + 7.0f * sinf(u * 7.0f) : my + curve * 24.0f * (1 - u * u);
  }
  const Tube &tb = s_tube[P_CORAL];
  for (int i = 0; i < n; i++) {
    int x = x0 + i;
    float f = colF[i];
    int ya = (int)(f - 6), yb = (int)(f + 6);
    if (ya < g_by0) ya = g_by0;
    if (yb > g_by1 - 1) yb = g_by1 - 1;
    float dxe = (x + 0.5f) - clampf(x + 0.5f, mx - mw, mx + mw);
    for (int y = ya; y <= yb; y++) {
      float dy = y + 0.5f - f;
      float d = sqrtf(dxe * dxe + dy * dy);
      float cov = clampf(HW + 0.5f - d, 0.0f, 1.0f);
      if (cov <= 0) continue;
      int idx = (int)((clampf(dy / HW, -1.0f, 1.0f) + 1.0f) * 15.5f);
      blendRGB(rowp(y) + x, tb.r[idx], tb.g[idx], tb.b[idx], (int)(cov * 256));
    }
  }
}

// round "o" mouth (surprised, talking): dark opening inside a coral glass ring
static void drawMouthO(float mx, float my, float mw, float open) {
  float rx = mw * (0.55f + 0.2f * (1 - open)) + 4, ry = 7 + open * 34, cyo = my + ry * 0.45f;
  int x0 = (int)(mx - rx - 6), x1 = (int)(mx + rx + 6), y0 = (int)(cyo - ry - 6), y1 = (int)(cyo + ry + 6);
  if (x0 < 0) x0 = 0;
  if (x1 > W - 1) x1 = W - 1;
  if (y0 < g_by0) y0 = g_by0;
  if (y1 > g_by1 - 1) y1 = g_by1 - 1;
  const Tube &tb = s_tube[P_CORAL];
  float mn = fminf(rx, ry);
  for (int y = y0; y <= y1; y++) {
    uint16_t *row = rowp(y);
    float uy = (y + 0.5f - cyo) / ry;
    float sh = 0.6f + 0.4f * clampf((1.0f - uy) / 1.6f, 0.0f, 1.0f);
    uint16_t dark = RGB565((int)(50 * sh), (int)(8 * sh), (int)(28 * sh));
    for (int x = x0; x <= x1; x++) {
      float ux = (x + 0.5f - mx) / rx;
      float dist = (sqrtf(ux * ux + uy * uy) - 1.0f) * mn;
      if (dist > 4.2f) continue;
      if (dist < -3.0f) {
        row[x] = dark;
      } else {
        float cov = clampf(3.9f - fabsf(dist), 0.0f, 1.0f);
        int idx = (int)((clampf(dist / 3.4f, -1.0f, 1.0f) + 1.0f) * 15.5f);
        if (cov > 0) blendRGB(row + x, tb.r[idx], tb.g[idx], tb.b[idx], (int)(cov * 256));
      }
    }
  }
}

// wide open laughing mouth: flat top, dark inside, tongue, coral rim
// flat top (the upper lip stays put), curved bottom (the jaw drops); laughing shows a tongue, snoring does not
static void drawMouthJaw(float mx, float cy_, float rx, float ry, bool tongue) {
  int x0 = (int)(mx - rx - 6), x1 = (int)(mx + rx + 6), y0 = (int)(cy_ - 6), y1 = (int)(cy_ + ry + 6);
  if (x0 < 0) x0 = 0;
  if (x1 > W - 1) x1 = W - 1;
  if (y0 < g_by0) y0 = g_by0;
  if (y1 > g_by1 - 1) y1 = g_by1 - 1;
  const Tube &tb = s_tube[P_CORAL];
  const uint16_t DARK = RGB565(50, 8, 28), TONGUE = RGB565(230, 90, 125);
  float mn = fminf(rx, ry);
  for (int y = y0; y <= y1; y++) {
    uint16_t *row = rowp(y);
    float py = y + 0.5f;
    float uy = (py - cy_) / ry;
    float ty = (py - cy_ - ry * 0.8f) / (ry * 0.42f);
    for (int x = x0; x <= x1; x++) {
      float px = x + 0.5f;
      float ux = (px - mx) / rx;
      float dist = (sqrtf(ux * ux + uy * uy) - 1.0f) * mn;   // > 0 outside the ellipse
      float d = fmaxf(dist, cy_ - py);                        // signed distance to the D (flat top)
      if (d > 3.6f) continue;
      if (d < -2.6f) {                                        // interior
        float tx = (px - mx) / (rx * 0.62f);
        row[x] = (tongue && tx * tx + ty * ty < 1.0f) ? TONGUE : DARK;
      } else {
        float rim = clampf(2.9f - fabsf(d), 0.0f, 1.0f);
        if (rim > 0) {
          int idx = (int)((clampf(d / 2.6f, -1.0f, 1.0f) + 1.0f) * 15.5f);
          blendRGB(row + x, tb.r[idx], tb.g[idx], tb.b[idx], (int)(rim * 256));
        }
      }
    }
  }
}

// Filled mouth in the colour of the eyes: the same glass gradient and highlight, no outline, softly rounded corners.
// Flat-ish top (the upper lip stays put), curved bottom (the jaw drops).
static void drawMouthFill(float mx, float topY, float rx, float ry, int pal) {
  int x0 = (int)(mx - rx - 4), x1 = (int)(mx + rx + 4), y0 = (int)(topY - 4), y1 = (int)(topY + ry + 6);
  if (x0 < 0) x0 = 0;
  if (x1 > W - 1) x1 = W - 1;
  if (y0 < g_by0) y0 = g_by0;
  if (y1 > g_by1 - 1) y1 = g_by1 - 1;
  const Tube &tb = s_tube[pal];
  const float K = 4.0f;                              // corner rounding, px
  float mn = fminf(rx, ry), cy_ = topY;
  for (int y = y0; y <= y1; y++) {
    uint16_t *row = rowp(y);
    float py = y + 0.5f;
    float uy = (py - cy_) / ry;
    int idx = (int)((clampf((py - topY) / (ry * 0.5f + 1.0f) - 1.0f, -1.0f, 1.0f) + 1.0f) * 15.5f);
    for (int x = x0; x <= x1; x++) {
      float ux = (x + 0.5f - mx) / rx;
      float de = (sqrtf(ux * ux + uy * uy) - 1.0f) * mn;   // > 0 outside the ellipse
      float dt = topY - py;                                 // > 0 above the top edge
      float h = fmaxf(K - fabsf(de - dt), 0.0f) / K;
      float d = fmaxf(de, dt) + h * h * K * 0.25f;          // smooth intersection: rounded corners
      float cov = clampf(0.5f - d, 0.0f, 1.0f);
      if (cov > 0.0f) blendRGB(row + x, tb.r[idx], tb.g[idx], tb.b[idx], (int)(cov * 256));
    }
  }
}

static void drawMouthD(float mx, float my, float mo) { drawMouthJaw(mx, my - 8, 38.0f * mo, 40.0f * (0.55f + 0.45f * mo), true); }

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
  float ey = EYE_Y0 + s_k[K_DY].x + gy * 14 + s_oy;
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
  float mx = 240 + gx * 7 + s_ox, my = 332 + gy * 6 + s_oy;
  bool talking = s_talking || s_mouthManual >= 0;
  float open = clampf(s_k[K_OPEN].x, 0.0f, 1.0f);
  bool propsTop = (m.props & (PR_STARS | PR_ZZZ | PR_SMOKE)) != 0;
  int top = (m.props & PR_SMOKE) ? 0 : (propsTop ? 30 : 70), bottom = 410;

  for (int band = 0; band < BANDS; band++) {
    g_by0 = band * BAND_H;
    g_by1 = g_by0 + BAND_H;
    bool content = g_by1 > top && g_by0 <= bottom;
    if (!content && g_blank[bufIndex][band]) continue;

    uint32_t tf0 = micros();
    memset(g_band, 0, (size_t)BAND_H * W * sizeof(uint16_t));
    g_fillUs += micros() - tf0;

    if (content) {
      // blush, only on the emotional faces
      if (s_k[K_CHEEK].x > 0.02f) {
        drawCheek(240 - (gap + 50) + gx * 8 + s_ox, 300 + gy * 5 + s_oy, s_k[K_CHEEK].x);
        drawCheek(240 + (gap + 50) + gx * 8 + s_ox, 300 + gy * 5 + s_oy, s_k[K_CHEEK].x);
      }
      // smoke puffs rise out of the top of the head
      if (m.props & PR_SMOKE) {
        for (int side = -1; side <= 1; side += 2) {
          for (int k = 0; k < 2; k++) {
            float q = fmodf(s_lt * 0.6f + k / 2.0f + (side > 0 ? 0.17f : 0.0f), 1.0f);
            float x = 240 + side * (80 + q * 28) + 7 * sinf(q * 7 + k * 2 + side) + s_ox;
            float y = 92 - q * 84;
            float sc = 0.6f + 1.0f * q;
            float al = clampf(q / 0.1f, 0.0f, 1.0f) * (1 - q) * 0.9f;
            blit(SPR_SMOKE, x, y, sc, sc, (int)(al * 256));
          }
        }
      }
      // the tongue hangs behind the mouth line
      if (m.props & PR_TONGUE) blit(SPR_TONGUE, mx + 14, my + 24, 1, 1);
      // mouth
      if (talking || m.mouth == M_O) {
        drawMouthO(mx, my, fmaxf(s_k[K_MW].x, 22.0f), talking ? open : fmaxf(open, 0.05f));
      } else if (m.mouth == M_D) {
        drawMouthD(mx, my, s_mo);
      } else if (m.mouth == M_SNORE) {
        drawMouthSnore(mx, my);
      } else if (m.mouth == M_GRUMP) {
        blit(SPR_MOUTH_RED, mx, my + 4, 1, 1);
      } else {
        drawMouthLine(mx, my, s_k[K_MW].x, s_k[K_CURVE].x, m.mouth == M_WAVY);
      }

      // eyes
      if (m.kind == EK_SHADES) {
        blit(SPR_SHADES, 240 + gx * 10 + s_ox, 204 + gy * 8 + s_oy, 1, 1);
      } else if (m.kind == EK_SPIRAL) {
        int f = ((int)s_spin) % 6;
        blit(SPR_SPIRAL_0 + f, cxL, ey, sxL, sy);
        blit(SPR_SPIRAL_0 + (6 - f) % 6, cxR, ey, sxR, sy);   // counter-rotating
      } else {
        if (m.eyeL >= 0) blit(m.eyeL, cxL, ey, sxL, sy);
        if (m.eyeR >= 0) blit(m.eyeR, cxR, ey, sxR, sy);
      }

      // brows
      if (s_k[K_BROWA].x > 0.02f && m.kind != EK_SHADES) {
        float ba = clampf(s_k[K_BROWA].x, 0.0f, 1.0f);
        const Tube &tb = s_tube[m.pal];
        for (int side = 0; side < 2; side++) {
          float inner = side == 0 ? +1.0f : -1.0f;
          float cx = side == 0 ? cxL : cxR;
          float bx = cx + gx * 8, by = ey - 64 - 22 + s_k[K_BROWDY].x - gy * 4;
          float r = s_k[K_BROWROT].x * 0.0174533f * (-inner);
          float dx = 28 * cosf(r), dy = 28 * sinf(r);
          drawTubeSeg(bx - dx, by - dy, bx + dx, by + dy, 4.2f, tb, ba);
        }
      }

      // props
      if (m.props & PR_TEAR) {   // a tear swells, rolls down and fades, again and again
        float q = fmodf(s_lt * 0.42f, 1.0f);
        float al = q < 0.12f ? q / 0.12f : (q > 0.7f ? (1 - q) / 0.3f : 1.0f);
        float sc = 0.55f + 0.45f * clampf(q * 2.5f, 0.0f, 1.0f);
        blit(SPR_TEAR, 240 - gap - 18 + gx * 20 + s_ox, ey + 62 + q * q * 84, sc, sc * (1 + 0.4f * q), (int)(al * 256));
      }
      if (m.props & PR_ZZZ) {    // zzz leave one after another, locked to the snore, spaced so they never touch
        float p = fmodf(s_lt / SNORE_S, 1.0f);
        for (int k = 0; k < 3; k++) {
          float a = fmodf(p - (0.40f + k * 0.17f) + 2.0f, 1.0f) / 0.55f;   // 0..1 over the life of this Z, >= 1: not alive
          if (a >= 1.0f) continue;
          float al = a < 0.15f ? a / 0.15f : (a > 0.7f ? (1 - a) / 0.3f : 1.0f);
          float sc = 0.6f + 0.6f * a;
          blit(SPR_Z, 330 + a * 92 + 4 * sinf(a * 7 + k * 2), 142 - a * 98, sc, sc, (int)(al * 256));
        }
      }
      if (m.props & PR_STARS) {
        static const float AN[3] = {0.3f, 2.4f, 4.5f};
        static const int SID[3] = {SPR_STAR_20, SPR_STAR_24, SPR_STAR_28};
        for (int k = 0; k < 3; k++) {
          float an = AN[k] + s_orbit;
          float sc = 1 + 0.25f * sinf(an);
          blit(SID[k], 240 + 112 * cosf(an), 94 + 22 * sinf(an), sc * 0.85f, sc * 0.85f);
        }
      }
      if ((m.props & PR_SPARKLE) && s_k[K_SPARK].x > 0.05f) {
        float sp = clampf(s_k[K_SPARK].x, 0.0f, 1.3f);
        float tl = sp * (0.75f + 0.25f * sinf(2 * (float)M_PI * 1.7f * s_lt)), tr = sp * (0.75f + 0.25f * sinf(2 * (float)M_PI * 1.7f * s_lt + 1.9f));
        blit(SPR_SPARKLE, cxL + 36, ey - 54, tl, tl);
        blit(SPR_SPARKLE, cxR + 36, ey - 54, tr, tr);
      }
      if (m.props & PR_JOY) {   // tears of joy fly out of the eyes
        for (int side = -1; side <= 1; side += 2) {
          for (int k = 0; k < 2; k++) {
            float q = fmodf(s_joy + 0.5f * k, 1.0f);
            float dx = k ? 14.0f : 0.0f, dy = k ? -20.0f : 0.0f;
            float tx = 240 + side * (gap + 48 + dx + 26 * q) + s_ox;
            float ty = ey + 6 + dy + 46 * q * q - 18 * q;
            float sc = 1.0f - 0.75f * q * q * q;
            blit(SPR_TEAR, tx, ty, sc, sc);
          }
        }
      }
    }
    g_blank[bufIndex][band] = !content;

    uint32_t tc0 = micros();
    memcpy(fb + g_by0 * W, g_band, (size_t)BAND_H * W * sizeof(uint16_t));
    g_copyUs += micros() - tc0;
  }
}
