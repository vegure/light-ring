#pragma once

#include "lr/agent.h"
#include "lr/app.h"

#define LR_PAIR_MS 60000u
#define LR_FORGET_MS 10000u
#define LR_AGENT_HOLD_MS 500u
#define LR_AGENT_MAX_MS 8000u

/* Coherent snapshot from the BLE host. A changed generation invalidates
 * gestures even if a desktop accidentally reuses the previous token. */
typedef struct {
    uint32_t generation;
    bool paired, pairing, ready;
    lr_agent_stream stream;
} lr_agent_peer;

typedef struct {
    bool enable, pair, forget, notify;
    uint32_t generation;
    uint8_t bytes[LR_AGENT_LEN];
} lr_agent_command;

typedef struct {
    lr_button key;
    bool offline, recording, eligible, armed, reset_pending, press_back, pressed, switched;
    uint32_t down_ms, token, generation, reset_ms;
    uint16_t gesture, seq;
    uint32_t visual_start, visual_token;
    uint8_t visual_state, visual_flags;
} lr_agent_controller;

void lr_agent_controller_init(lr_agent_controller *c, lr_wake wake);

/* No platform calls or dynamic allocation. The normal application retains
 * ownership of its thermal and medium/boost guards, NVS and deep sleep. */
void lr_agent_step(lr_agent_controller *c, lr_app *app, const lr_app_input *in,
                   lr_app_output *out, const lr_agent_peer *peer, uint32_t now_ms,
                   bool sensing_ok, lr_agent_command *cmd);
