#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "lr/types.h"

#define LR_AGENT_LEN 20u
#define LR_AGENT_TTL_MS 6000u
#define LR_AGENT_UNKNOWN_PERCENT 255u

enum lr_agent_state {
    LR_AGENT_UNKNOWN, LR_AGENT_IDLE, LR_AGENT_RUNNING, LR_AGENT_INPUT,
    LR_AGENT_APPROVAL, LR_AGENT_SERVICE, LR_AGENT_SUCCESS, LR_AGENT_FAILED,
    LR_AGENT_STOPPED
};

enum lr_agent_flags {
    LR_AGENT_QUOTA = 1, LR_AGENT_MIC = 2, LR_AGENT_ARMED = 4, LR_AGENT_DEMO = 8
};

enum lr_agent_action {
    LR_AGENT_NEXT = 1, LR_AGENT_ASK_QUOTA, LR_AGENT_BEGIN, LR_AGENT_END, LR_AGENT_CANCEL
};

/* The wire uses little endian, not the ABI of this structure. */
typedef struct {
    uint32_t token;
    uint16_t seq, done, total;
    uint8_t provider, state, flags, short_left, week_left, volume;
} lr_agent_frame;

typedef struct {
    lr_agent_frame frame;
    uint32_t received_ms;
    bool seen;
} lr_agent_stream;

bool lr_agent_decode(const uint8_t *packet, size_t len, lr_agent_frame *out);
/* One stream per BLE connection. Expiration never reopens an old sequence. */
bool lr_agent_receive(lr_agent_stream *s, const uint8_t *packet, size_t len, uint32_t now_ms);
bool lr_agent_fresh(const lr_agent_stream *s, uint32_t now_ms);
bool lr_agent_event(uint8_t bytes[LR_AGENT_LEN], uint8_t action, uint32_t token,
                    uint16_t seq, uint16_t gesture);

/* Null frame means offline. LEDs are in physical chain order, in linear RGB. */
void lr_agent_render(const lr_agent_frame *frame, uint32_t time_ms, uint32_t cap_ma,
                     lr_rgb rgb[LR_LED_COUNT]);
/* Same pure C renderer in the macOS virtual ring. NULL,0 represents loss of link. */
bool lr_agent_preview(const uint8_t *packet, size_t len, uint32_t time_ms, uint32_t cap_ma,
                      uint8_t *rgb, size_t rgb_len);
