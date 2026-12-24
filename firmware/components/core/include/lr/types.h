#pragma once

#include <stdbool.h>
#include <stdint.h>

#define LR_LED_COUNT 76
#define LR_RING_COUNT 3
#define LR_PI 3.14159265358979f

typedef struct {
    uint8_t r, g, b;
} lr_rgb;

typedef struct {
    float x, y, z;
} lr_vec3;

static inline lr_vec3 lr_v3(float x, float y, float z) { return (lr_vec3){x, y, z}; }
static inline lr_vec3 lr_v3_add(lr_vec3 a, lr_vec3 b) { return lr_v3(a.x + b.x, a.y + b.y, a.z + b.z); }
static inline lr_vec3 lr_v3_sub(lr_vec3 a, lr_vec3 b) { return lr_v3(a.x - b.x, a.y - b.y, a.z - b.z); }
static inline lr_vec3 lr_v3_scale(lr_vec3 a, float k) { return lr_v3(a.x * k, a.y * k, a.z * k); }
static inline float lr_v3_dot(lr_vec3 a, lr_vec3 b) { return a.x * b.x + a.y * b.y + a.z * b.z; }
