// Host stubs so firmware/face_board/src/face.cpp can be compiled on the PC and rendered to PNG (see host_render.cpp).
#pragma once
#include <stdint.h>
#include <stdlib.h>
#include <stddef.h>
#define MALLOC_CAP_SPIRAM 1
#define MALLOC_CAP_INTERNAL 2
#define MALLOC_CAP_8BIT 4
static inline void *heap_caps_malloc(size_t n, int) { return malloc(n); }
uint32_t millis();
uint32_t micros();
uint32_t esp_random();
