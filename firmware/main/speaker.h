#pragma once

#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "esp_err.h"
#include "lr/audio.h"
#include "sdkconfig.h"

esp_err_t speaker_init(void);
lr_audio_state speaker_state(void);
void speaker_command(lr_audio_action action);
void speaker_sleep(void);
bool speaker_stream(const int16_t *mono, size_t samples);

#ifdef CONFIG_LR_VOICE
/* The mic task is the only producer. Only the speaker task runs the HTTPS client. */
void speaker_capture(const int32_t *slots, size_t count);
bool voice_init(void); /* prepare the radio lock only, no connection */
bool voice_exchange(const uint8_t *recording, size_t length);
void voice_disconnect(void);
#endif
