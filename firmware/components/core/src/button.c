#include "lr/button.h"

void lr_button_ignore_current(lr_button *b)
{
    b->raw = b->pressed = true;
    b->raw_ms = LR_BTN_DEBOUNCE_MS;
    b->held_ms = 0;
    b->pending_click = false;
    b->consumed = true;
}

lr_button_event lr_button_update(lr_button *b, bool raw_pressed, uint32_t dt_ms)
{
    if (raw_pressed != b->raw) {
        b->raw = raw_pressed;
        b->raw_ms = 0;
    } else if (b->raw_ms < LR_BTN_DEBOUNCE_MS) {
        b->raw_ms += dt_ms;
    }

    bool was = b->pressed;
    if (b->raw_ms >= LR_BTN_DEBOUNCE_MS) {
        b->pressed = b->raw;
    }

    if (b->pressed) {
        if (!was) {
            b->held_ms = 0;
            b->consumed = false;
        }
        b->held_ms += dt_ms;
        if (!b->consumed && b->held_ms >= LR_BTN_VERY_LONG_MS) {
            b->consumed = true;
            b->pending_click = false;
            return LR_BTN_VERY_LONG;
        }
        return LR_BTN_NONE;
    }

    if (was) {
        if (b->consumed) {
            return LR_BTN_NONE;
        }
        if (b->held_ms >= LR_BTN_LONG_MS) {
            b->pending_click = false;
            return LR_BTN_LONG;
        }
        if (b->pending_click) {
            b->pending_click = false;
            return LR_BTN_DOUBLE;
        }
        b->pending_click = true;
        b->gap_ms = 0;
        return LR_BTN_NONE;
    }

    if (b->pending_click) {
        b->gap_ms += dt_ms;
        if (b->gap_ms >= LR_BTN_DOUBLE_GAP_MS) {
            b->pending_click = false;
            return LR_BTN_CLICK;
        }
    }
    return LR_BTN_NONE;
}
