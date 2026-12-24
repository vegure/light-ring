#pragma once

#include <stdbool.h>
#include <stdint.h>

#define LR_BTN_DEBOUNCE_MS 20
#define LR_BTN_DOUBLE_GAP_MS 300
#define LR_BTN_LONG_MS 1500
#define LR_BTN_VERY_LONG_MS 5000

typedef enum {
    LR_BTN_NONE,
    LR_BTN_CLICK,
    LR_BTN_DOUBLE,
    LR_BTN_LONG,      /* reported on release */
    LR_BTN_VERY_LONG, /* reported while still held */
} lr_button_event;

typedef struct {
    bool raw, pressed;
    uint32_t raw_ms;  /* time the raw level has been unchanged */
    uint32_t held_ms;
    uint32_t gap_ms;
    bool pending_click;
    bool consumed;    /* ignore the current press */
} lr_button;

/* Call while the key is already down (e.g. it woke the chip) to swallow that press. */
void lr_button_ignore_current(lr_button *b);
lr_button_event lr_button_update(lr_button *b, bool raw_pressed, uint32_t dt_ms);
