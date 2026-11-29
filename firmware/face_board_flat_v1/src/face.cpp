#include "face.h"

#include <Arduino.h>
#include <math.h>
#include <string.h>
#include <strings.h>

static const int W = 480, H = 480;
static const float CX = 240.0f;
static const float EYE_Y = 205.0f;
static const float MOUTH_Y = 335.0f;
static const float CHEEK_Y = 300.0f;

// ---------------------------------------------------------------- parameters per emotion
struct Params {
  float eyeA, eyeB;    // eye half width, half height (px)
  float eyeGap;        // half distance between the eye centres
  float eyeDy;         // vertical offset of both eyes
  float lidIn, lidOut; // upper lid: px cut from the top at the inner / outer edge of the eye
  float lowerCut;      // 0..1, happy "^ ^" eyes: cuts the bottom away
  float mouthW;        // half width of the mouth
  float mouthCurve;    // -1 frown .. +1 smile
  float mouthOpen;     // 0..1
  float cheek;         // 0..1 blush
};

static const Params PRESET[EMO_COUNT] = {
    //  eyeA eyeB gap  dy   lidIn lidOut low   mW  curve   open   cheek
    {52, 70, 100, 0, 0, 0, 0.0f, 38, 0.45f, 0.0f, 0.50f},    // neutral
    {52, 64, 100, 2, 0, 0, 0.55f, 46, 1.00f, 0.0f, 0.95f},   // happy
    {50, 66, 100, 12, 0, 40, 0.0f, 34, -0.70f, 0.0f, 0.15f}, // sad
    {54, 58, 104, 4, 46, 4, 0.0f, 36, -0.35f, 0.0f, 0.10f},  // angry
    {58, 84, 104, -6, 0, 0, 0.0f, 30, 0.0f, 0.75f, 0.30f},   // surprised
    {52, 70, 98, 8, 62, 62, 0.0f, 32, 0.15f, 0.0f, 0.40f},   // sleepy
};

static const char *NAMES[EMO_COUNT] = {"neutral", "happy", "sad", "angry", "surprised", "sleepy"};

const char *emotionName(Emotion e) { return e >= 0 && e < EMO_COUNT ? NAMES[e] : "?"; }

bool emotionFromName(const char *name, Emotion *out) {
  for (int i = 0; i < EMO_COUNT; i++) {
    if (strcasecmp(name, NAMES[i]) == 0) {
      *out = (Emotion)i;
      return true;
    }
  }
  return false;
}

// ---------------------------------------------------------------- state
static Params s_cur = PRESET[EMO_NEUTRAL];
static Emotion s_base = EMO_NEUTRAL;
static Emotion s_react = EMO_NEUTRAL;
static uint32_t s_reactUntil = 0;

static float s_gx = 0, s_gy = 0;  // smoothed gaze
static float s_tx = 0, s_ty = 0;  // gaze target
static uint32_t s_gazeHoldUntil = 0;
static uint32_t s_nextWander = 0;

static float s_blink = 0;  // 0 open .. 1 closed
static uint32_t s_blinkStart = 0;
static bool s_blinking = false;
static uint32_t s_nextBlink = 0;

static bool s_auto = true;
static bool s_talking = false;
static float s_mouthManual = -1;
static float s_talkPhase = 0;

static float frand(float lo, float hi) { return lo + (hi - lo) * (float)(esp_random() & 0xFFFF) / 65535.0f; }
static float clampf(float v, float lo, float hi) { return v < lo ? lo : (v > hi ? hi : v); }

void faceBegin() {
  s_cur = PRESET[EMO_NEUTRAL];
  s_cur.eyeB = 4;  // start with closed eyes: they open over the first frames
  s_nextBlink = millis() + 2500;
  s_nextWander = millis() + 2000;
}

void faceSetEmotion(Emotion e) { s_base = e; }
Emotion faceEmotion() { return s_base; }

void faceSetGaze(float x, float y) {
  s_tx = clampf(x, -1.0f, 1.0f);
  s_ty = clampf(y, -1.0f, 1.0f);
  s_gazeHoldUntil = millis() + 5000;
}

void faceBlink() {
  if (!s_blinking) {
    s_blinking = true;
    s_blinkStart = millis();
  }
}

void faceSetTalking(bool on) { s_talking = on; }
void faceSetMouth(float open01) { s_mouthManual = open01 < 0 ? -1 : fminf(open01, 1.0f); }
void faceSetAuto(bool on) { s_auto = on; }
bool faceAuto() { return s_auto; }
void faceGaze(float *x, float *y) {
  *x = s_gx;
  *y = s_gy;
}

void faceReact(Emotion e, uint32_t ms) {
  s_react = e;
  s_reactUntil = millis() + ms;
}

void faceTouch(bool down, int x, int y) {
  if (down) {  // look at the finger; the panel centre is the face centre
    s_tx = clampf((x - CX) / 200.0f, -1.0f, 1.0f);
    s_ty = clampf((y - CX) / 200.0f, -1.0f, 1.0f);
    s_gazeHoldUntil = millis() + 1500;
  }
}

static void approach(float &v, float target, float k) { v += (target - v) * k; }

void faceUpdate(float dt, uint32_t now) {
  float k = 1.0f - expf(-dt / 0.09f);

  Emotion e = (s_reactUntil > now) ? s_react : s_base;
  Params t = PRESET[e];

  if (s_talking) {
    s_talkPhase += dt;
    float a = fabsf(sinf(s_talkPhase * 9.0f)) * fabsf(sinf(s_talkPhase * 5.3f + 1.0f));
    t.mouthOpen = 0.12f + 0.62f * a;
    t.mouthCurve = 0.1f;
  }
  if (s_mouthManual >= 0) t.mouthOpen = s_mouthManual;

  float *c = &s_cur.eyeA, *g = &t.eyeA;
  for (int i = 0; i < (int)(sizeof(Params) / sizeof(float)); i++) approach(c[i], g[i], k);

  if (s_auto) {
    if (now >= s_nextBlink && !s_blinking) {
      faceBlink();
      s_nextBlink = now + (uint32_t)frand(2200, 6000);
    }
    if (now >= s_gazeHoldUntil && now >= s_nextWander) {
      s_tx = frand(-0.45f, 0.45f);
      s_ty = frand(-0.25f, 0.2f);
      s_nextWander = now + (uint32_t)frand(1200, 3500);
    }
  } else if (now >= s_gazeHoldUntil) {
    s_tx = 0;
    s_ty = 0;
  }
  float kg = 1.0f - expf(-dt / 0.07f);
  approach(s_gx, s_tx, kg);
  approach(s_gy, s_ty, kg);

  if (s_blinking) {
    float tms = (float)(now - s_blinkStart);
    float down = (e == EMO_SLEEPY) ? 160.0f : 70.0f, up = (e == EMO_SLEEPY) ? 200.0f : 90.0f;
    if (tms < down) {
      s_blink = tms / down;
    } else if (tms < down + up) {
      s_blink = 1.0f - (tms - down) / up;
    } else {
      s_blink = 0;
      s_blinking = false;
    }
  }
}

// ---------------------------------------------------------------- drawing
static inline uint16_t pack(int r, int g, int b) { return (uint16_t)(((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)); }

// Blend colour (r,g,b) over the pixel with coverage a (0..256).
static inline void blendPx(uint16_t *p, int r, int g, int b, int a) {
  if (a <= 0) return;
  if (a >= 256) {
    *p = pack(r, g, b);
    return;
  }
  uint16_t d = *p;
  int dr = (d >> 8) & 0xF8, dg = (d >> 3) & 0xFC, db = (d << 3) & 0xF8;
  dr += ((r - dr) * a) >> 8;
  dg += ((g - dg) * a) >> 8;
  db += ((b - db) * a) >> 8;
  *p = pack(dr, dg, db);
}

static inline int cov256(float c) { return (int)(clampf(c, 0.0f, 1.0f) * 256.0f); }

// Rendering happens in internal-RAM bands and each band is copied to the (slow) PSRAM frame buffer in one go.
static const int BAND_H = 40;
static const int BANDS = H / BAND_H;
static uint16_t *g_band = nullptr;  // W * BAND_H pixels in internal RAM
static int g_by0 = 0, g_by1 = 0;    // rows of the current band: [g_by0, g_by1)

static inline uint16_t *rowPtr(int y) { return g_band + (y - g_by0) * W; }
// Clip a shape's rows to the current band. false if the shape is not in this band.
static inline bool clipRows(int &y0, int &y1) {
  if (y0 < 0) y0 = 0;
  if (y1 > H - 1) y1 = H - 1;
  if (y0 < g_by0) y0 = g_by0;
  if (y1 > g_by1 - 1) y1 = g_by1 - 1;
  return y0 <= y1;
}

struct Box {
  int x0, x1, y0, y1;
};

// Eye: rounded box with a slanted upper lid and an optional lower cut. Interior pixels are written without any sqrt.
static Box eyeBox(float ecx, float ecy, float a, float b) { return {(int)(ecx - a - 2), (int)(ecx + a + 2), (int)(ecy - b - 2), (int)(ecy + b + 2)}; }

static void drawEye(float ecx, float ecy, float a, float b, int inner, float lidIn, float lidOut, float lowerCut) {
  if (b < 2.0f || a < 2.0f) return;
  Box bx = eyeBox(ecx, ecy, a, b);
  int x0 = bx.x0 < 0 ? 0 : bx.x0, x1 = bx.x1 > W - 1 ? W - 1 : bx.x1, y0 = bx.y0, y1 = bx.y1;
  if (!clipRows(y0, y1)) return;
  float r = fminf(a, b) * 0.86f;
  float inner2 = (r - 2.0f) * (r - 2.0f);
  float hx = -a * 0.34f, hy = -b * 0.42f;

  // per-column values: lid line and lower cut line
  static float colLid[260], colLow[260];
  int nx = x1 - x0 + 1;
  if (nx > 260) return;
  for (int i = 0; i < nx; i++) {
    float px = (float)(x0 + i) + 0.5f - ecx;
    float t = clampf((px * inner + a) / (2.0f * a), 0.0f, 1.0f);
    colLid[i] = -b + lidOut + (lidIn - lidOut) * t;
    if (lowerCut > 0.001f) {
      float u = px / a;
      colLow[i] = b - lowerCut * 2.0f * b * sqrtf(fmaxf(0.0f, 1.0f - u * u));
    } else {
      colLow[i] = 1e9f;
    }
  }

  for (int y = y0; y <= y1; y++) {
    float py = (float)y + 0.5f - ecy;
    float tcol = clampf((py + b) / (2.0f * b), 0.0f, 1.0f);
    int cr = 150 - (int)(80 * tcol), cg = 232 - (int)(60 * tcol), cb = 255 - (int)(15 * tcol);
    uint16_t full = pack(cr, cg, cb);
    float qy = fabsf(py) - b + r;
    uint16_t *row = rowPtr(y);
    for (int i = 0; i < nx; i++) {
      int x = x0 + i;
      float px = (float)x + 0.5f - ecx;
      float qx = fabsf(px) - a + r;
      float d;
      bool sure = false;
      if (qx > 0.0f && qy > 0.0f) {          // corner region
        float q2 = qx * qx + qy * qy;
        if (q2 < inner2) sure = true;
        else d = sqrtf(q2) - r;
      } else {                                // straight edges: no sqrt
        d = fmaxf(qx, qy) - r;
        if (d < -1.0f) sure = true;
      }
      float cv = sure ? 1.0f : 0.5f - d;
      if (cv <= 0.0f) continue;
      float lid = py - colLid[i] + 0.5f;
      if (lid < cv) cv = lid;
      float low = colLow[i] - py + 0.5f;
      if (low < cv) cv = low;
      if (cv <= 0.0f) continue;
      int al = cv >= 1.0f ? 256 : (int)(cv * 256.0f);
      if (al >= 256) row[x] = full; else blendPx(row + x, cr, cg, cb, al);
      // highlights, only evaluated near them
      float dx = px - hx, dy = py - hy;
      float ch = 0;
      if (fabsf(dx) < 15.0f && fabsf(dy) < 15.0f) ch = clampf(0.5f - (sqrtf(dx * dx + dy * dy) - 13.0f), 0.0f, 1.0f);
      float dx2 = px - (hx + 24.0f), dy2 = py - (hy + 26.0f);
      if (fabsf(dx2) < 8.0f && fabsf(dy2) < 8.0f) ch = fmaxf(ch, clampf(0.5f - (sqrtf(dx2 * dx2 + dy2 * dy2) - 6.0f), 0.0f, 1.0f));
      if (ch > 0) blendPx(row + x, 255, 255, 255, (int)(ch * al));
    }
  }
}

static Box cheekBox(float ccx, float ccy, float R) { return {(int)(ccx - R - 2), (int)(ccx + R + 2), (int)(ccy - R - 2), (int)(ccy + R + 2)}; }

static void drawCheek(float ccx, float ccy, float R, float strength) {
  if (strength < 0.02f) return;
  Box bx = cheekBox(ccx, ccy, R);
  int x0 = bx.x0 < 0 ? 0 : bx.x0, x1 = bx.x1 > W - 1 ? W - 1 : bx.x1, y0 = bx.y0, y1 = bx.y1;
  if (!clipRows(y0, y1)) return;
  const float FEATHER = 16.0f;
  float rin = R - FEATHER, rin2 = rin * rin, rout2 = R * R;
  int aFull = (int)(strength * 0.6f * 256.0f);
  for (int y = y0; y <= y1; y++) {
    uint16_t *row = rowPtr(y);
    float dy = y + 0.5f - ccy;
    for (int x = x0; x <= x1; x++) {
      float dx = x + 0.5f - ccx;
      float d2 = dx * dx + dy * dy;
      if (d2 >= rout2) continue;
      if (d2 <= rin2) {
        blendPx(row + x, 255, 105, 150, aFull);
      } else {
        float c = (R - sqrtf(d2)) / FEATHER;
        blendPx(row + x, 255, 105, 150, (int)(c * aFull));
      }
    }
  }
}

static const float MOUTH_H0 = 26.0f;  // sag of a full smile
static const float MOUTH_TH = 7.0f;   // stroke width

static Box mouthBox(float mx, float my, float mw, float curve, float open) {
  float amp = fabsf(curve * MOUTH_H0);
  Box b = {(int)(mx - mw - MOUTH_TH - 2), (int)(mx + mw + MOUTH_TH + 2), (int)(my - amp - MOUTH_TH - 3), (int)(my + amp + MOUTH_TH + 3)};
  if (open > 0.04f) {
    float rx = mw * (0.55f + 0.2f * (1.0f - open)), ry = 5.0f + open * 34.0f, cy = my + ry * 0.5f;
    if ((int)(mx - rx - 2) < b.x0) b.x0 = (int)(mx - rx - 2);
    if ((int)(mx + rx + 2) > b.x1) b.x1 = (int)(mx + rx + 2);
    if ((int)(cy - ry - 2) < b.y0) b.y0 = (int)(cy - ry - 2);
    if ((int)(cy + ry + 2) > b.y1) b.y1 = (int)(cy + ry + 2);
  }
  return b;
}

static void drawMouth(float mx, float my, float mw, float curve, float open) {
  float amp = curve * MOUTH_H0;
  float lineAlpha = 1.0f - clampf(open * 1.6f, 0.0f, 1.0f);
  if (lineAlpha > 0.02f) {
    int x0 = (int)(mx - mw - MOUTH_TH - 2), x1 = (int)(mx + mw + MOUTH_TH + 2);
    int y0 = (int)(my - fabsf(amp) - MOUTH_TH - 3), y1 = (int)(my + fabsf(amp) + MOUTH_TH + 3);
    if (x0 < 0) x0 = 0;
    if (x1 > W - 1) x1 = W - 1;
    if (clipRows(y0, y1)) {
      static float colF[200], colInv[200];
      int nx = x1 - x0 + 1;
      if (nx <= 200) {
        for (int i = 0; i < nx; i++) {
          float u = (x0 + i + 0.5f - mx) / mw;
          if (fabsf(u) <= 1.0f) {
            float slope = -2.0f * amp * u / mw;
            colF[i] = my + amp * (1.0f - u * u);
            colInv[i] = 1.0f / sqrtf(1.0f + slope * slope);
          } else {
            colF[i] = 1e9f;  // beyond the round end cap
            colInv[i] = 0;
          }
        }
        for (int y = y0; y <= y1; y++) {
          uint16_t *row = rowPtr(y);
          float yy = y + 0.5f;
          for (int i = 0; i < nx; i++) {
            float d;
            if (colF[i] < 1e8f) {
              d = fabsf(yy - colF[i]) * colInv[i];
            } else {
              float ex = fabsf(x0 + i + 0.5f - mx) - mw, ey = yy - my;
              if (ex > MOUTH_TH + 1 || fabsf(ey) > MOUTH_TH + 1) continue;
              d = sqrtf(ex * ex + ey * ey);
            }
            float c = (MOUTH_TH * 0.5f + 0.5f - d);
            if (c <= 0) continue;
            if (c > 1) c = 1;
            blendPx(row + x0 + i, 255, 150, 175, (int)(c * lineAlpha * 256));
          }
        }
      }
    }
  }
  if (open > 0.04f) {
    float rx = mw * (0.55f + 0.2f * (1.0f - open)), ry = 5.0f + open * 34.0f;
    float cy = my + ry * 0.5f, mn = fminf(rx, ry);
    int x0 = (int)(mx - rx - 2), x1 = (int)(mx + rx + 2), y0 = (int)(cy - ry - 2), y1 = (int)(cy + ry + 2);
    if (x0 < 0) x0 = 0;
    if (x1 > W - 1) x1 = W - 1;
    if (!clipRows(y0, y1)) return;
    float eIn = 1.0f - 1.5f / mn, eIn2 = eIn * eIn;   // surely inside
    float eOut = 1.0f + 1.0f / mn, eOut2 = eOut * eOut;  // surely outside
    for (int y = y0; y <= y1; y++) {
      uint16_t *row = rowPtr(y);
      float uy = (y + 0.5f - cy) / ry;
      for (int x = x0; x <= x1; x++) {
        float ux = (x + 0.5f - mx) / rx;
        float e2 = ux * ux + uy * uy;
        if (e2 >= eOut2) continue;
        float c = 1.0f, e = 0;
        if (e2 > eIn2) {
          e = sqrtf(e2);
          c = clampf(0.5f - (e - 1.0f) * mn, 0.0f, 1.0f);
          if (c <= 0) continue;
        }
        int al = cov256(c);
        blendPx(row + x, 72, 12, 36, al);
        if (uy > 0.25f) {
          float tongue = 1.0f;
          if (e2 > 0.64f) {  // within the soft edge of the tongue
            if (e == 0) e = sqrtf(e2);
            tongue = clampf(0.5f - (e - 0.8f) * mn, 0.0f, 1.0f);
          }
          if (tongue > 0) blendPx(row + x, 226, 108, 138, (int)(tongue * al));
        }
      }
    }
  }
}

static uint32_t g_copyUs = 0, g_fillUs = 0;
static bool g_blank[2][BANDS];  // this frame buffer's band is known to hold only background

void faceTimings(float *fillMs, float *copyMs) {
  *fillMs = g_fillUs / 1000.0f;
  *copyMs = g_copyUs / 1000.0f;
}

void faceRender(uint16_t *fb, int bufIndex) {
  g_copyUs = 0;
  g_fillUs = 0;
  if (!g_band) g_band = (uint16_t *)heap_caps_malloc(W * BAND_H * sizeof(uint16_t), MALLOC_CAP_INTERNAL | MALLOC_CAP_8BIT);
  if (!g_band) return;

  const Params &p = s_cur;
  float eyeH = p.eyeB * (1.0f - 0.94f * s_blink);
  float ox = s_gx * 26.0f, oy = s_gy * 18.0f + p.eyeDy;
  float ey = EYE_Y + oy;
  float lx = CX - p.eyeGap + ox, rx = CX + p.eyeGap + ox;
  float mx = CX + ox * 0.35f, my = MOUTH_Y + s_gy * 6.0f;
  float cl = CX - p.eyeGap - 52.0f, cr = CX + p.eyeGap + 52.0f;

  // rows the face touches: bands outside are plain background
  int top = H, bottom = 0;
  Box boxes[4] = {eyeBox(lx, ey, p.eyeA, p.eyeB), cheekBox(cl, CHEEK_Y, 36.0f), mouthBox(mx, my, p.mouthW, p.mouthCurve, p.mouthOpen), eyeBox(rx, ey, p.eyeA, p.eyeB)};
  for (const Box &b : boxes) {
    if (b.y0 < top) top = b.y0;
    if (b.y1 > bottom) bottom = b.y1;
  }

  for (int band = 0; band < BANDS; band++) {
    g_by0 = band * BAND_H;
    g_by1 = g_by0 + BAND_H;
    bool content = g_by1 > top && g_by0 <= bottom;
    if (!content && g_blank[bufIndex][band]) continue;  // already background in this buffer

    uint32_t tf0 = micros();
    memset(g_band, 0, (size_t)(g_by1 - g_by0) * W * sizeof(uint16_t));  // background: black
    g_fillUs += micros() - tf0;

    if (content) {
      drawCheek(cl, CHEEK_Y, 36.0f, p.cheek);
      drawCheek(cr, CHEEK_Y, 36.0f, p.cheek);
      drawMouth(mx, my, p.mouthW, p.mouthCurve, p.mouthOpen);
      drawEye(lx, ey, p.eyeA, eyeH, +1, p.lidIn, p.lidOut, p.lowerCut);   // left eye: inner side is +x
      drawEye(rx, ey, p.eyeA, eyeH, -1, p.lidIn, p.lidOut, p.lowerCut);   // right eye: inner side is -x
    }
    g_blank[bufIndex][band] = !content;

    uint32_t tc0 = micros();
    memcpy(fb + g_by0 * W, g_band, (size_t)(g_by1 - g_by0) * W * sizeof(uint16_t));
    g_copyUs += micros() - tc0;
  }
}
