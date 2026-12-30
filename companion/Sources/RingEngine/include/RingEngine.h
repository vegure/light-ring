#pragma once
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>

// Small ABI for the portable firmware. No copy of the LED model or power limiter.
bool lr_agent_preview(const uint8_t *, size_t, uint32_t, uint32_t, uint8_t *, size_t);
void lr_led_xy(int, float *, float *);
bool lr_agent_event(uint8_t [20], uint8_t, uint32_t, uint16_t, uint16_t);
