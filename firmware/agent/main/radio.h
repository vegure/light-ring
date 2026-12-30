#pragma once

#include "lr/controller.h"

/* Called only by the board loop. Never wait for the BLE peer or NVS here. */
lr_agent_peer radio_snapshot(void);
void radio_submit(const lr_agent_command *cmd);
void radio_quiesce(void);
