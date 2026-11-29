// Renders every face with the real face.cpp and the real sprite blob on the PC: one PPM per emotion (frame at t seconds), no hardware.
//   build (from the repo root, scratch dir S for the outputs):
//     (cd firmware/face_board && ld -r -b binary -o $S/lumi_blob.o assets/lumi.bin)
//     g++ -O2 -std=c++17 -Ipc/host_face -o $S/host_render pc/host_face/host_render.cpp firmware/face_board/src/face.cpp $S/lumi_blob.o
//     $S/host_render $S/out 1.0 && (cd pc && .venv/bin/python -I host_face/montage.py $S/out $S/sheet.png)
//   usage: host_render <out_dir> [seconds=1.0]   (seconds of animation before each face is captured; render time printed is the PC's, not the board's)
#include <stdio.h>
#include <string.h>
#include <stdlib.h>
#include <time.h>
#include "../../firmware/face_board/src/face.h"

static uint32_t g_ms = 0;
uint32_t millis() { return g_ms; }
uint32_t micros() { return g_ms * 1000u; }
static uint32_t g_rs = 12345;
uint32_t esp_random() { g_rs = g_rs * 1664525u + 1013904223u; return g_rs >> 8; }

int main(int argc, char **argv) {
  const char *dir = argc > 1 ? argv[1] : ".";
  float secs = argc > 2 ? atof(argv[2]) : 1.0f;
  static uint16_t fb[480 * 480];
  faceBegin();
  faceSetAuto(false);
  struct timespec t0, t1;
  for (int e = 0; e < EMO_COUNT; e++) {
    faceSetEmotion((Emotion)e);
    int steps = (int)(secs * 50);
    for (int i = 0; i < steps; i++) {
      g_ms += 20;
      faceUpdate(0.02f, g_ms);
    }
    for (int b = 0; b < 2; b++) faceRender(fb, b);   // both buffers, as the board does
    clock_gettime(CLOCK_MONOTONIC, &t0);
    faceRender(fb, 0);
    clock_gettime(CLOCK_MONOTONIC, &t1);
    char path[512];
    snprintf(path, sizeof path, "%s/%s.ppm", dir, emotionName((Emotion)e));
    FILE *f = fopen(path, "wb");
    fprintf(f, "P6\n480 480\n255\n");
    for (int i = 0; i < 480 * 480; i++) {
      uint16_t p = fb[i];
      unsigned char rgb[3] = {(unsigned char)(((p >> 11) & 31) * 255 / 31), (unsigned char)(((p >> 5) & 63) * 255 / 63), (unsigned char)((p & 31) * 255 / 31)};
      fwrite(rgb, 1, 3, f);
    }
    fclose(f);
    printf("%-10s shown=%s  render %.1f ms (host)\n", emotionName((Emotion)e), emotionName(faceShown()), (t1.tv_nsec - t0.tv_nsec) / 1e6 + (t1.tv_sec - t0.tv_sec) * 1e3);
  }
  return 0;
}
