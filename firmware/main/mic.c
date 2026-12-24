/* ICS-43434 on I2S. A task owns the channel so that reads never block the main loop. */
#include "drivers.h"

#include <stdatomic.h>

#include "board.h"
#include "driver/i2s_std.h"
#include "esp_check.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "lr/audio.h"
#include "speaker.h"

#define SAMPLE_RATE 32000
#define BLOCK 512 /* 16 ms */
#define WARMUP_BLOCKS 6

static const char *TAG = "mic";
static i2s_chan_handle_t rx;
static atomic_bool wanted, running;
static _Atomic float latest;

static void task(void *arg)
{
    static int32_t block[BLOCK];
    int warmup = 0;
    for (;;) {
        if (wanted != running) {
            if (wanted && i2s_channel_enable(rx) == ESP_OK) {
                running = true;
                warmup = WARMUP_BLOCKS;
            } else if (!wanted) {
                i2s_channel_disable(rx);
                latest = 0;
                running = false;
            }
        }
        size_t bytes = 0;
        if (!running) {
            vTaskDelay(pdMS_TO_TICKS(10));
        } else if (i2s_channel_read(rx, block, sizeof(block), &bytes, 100) == ESP_OK) {
#ifdef CONFIG_LR_VOICE
            speaker_capture(block, bytes / sizeof(block[0]));
#endif
            if (warmup > 0) {
                warmup--;
            } else {
                latest = lr_audio_rms(block, bytes / sizeof(block[0]));
            }
        }
    }
}

esp_err_t mic_init(void)
{
    const i2s_chan_config_t chan_cfg = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_0, I2S_ROLE_MASTER);
    ESP_RETURN_ON_ERROR(i2s_new_channel(&chan_cfg, NULL, &rx), TAG, "channel");

    i2s_std_config_t cfg = {
        .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(SAMPLE_RATE),
        .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_32BIT, I2S_SLOT_MODE_MONO),
        .gpio_cfg = {
            .mclk = I2S_GPIO_UNUSED,
            .bclk = PIN_I2S_SCK,
            .ws = PIN_I2S_WS,
            .dout = I2S_GPIO_UNUSED,
            .din = PIN_I2S_SD,
        },
    };
    cfg.slot_cfg.slot_mask = I2S_STD_SLOT_LEFT; /* assumes the L/R pin is tied low */
    ESP_RETURN_ON_ERROR(i2s_channel_init_std_mode(rx, &cfg), TAG, "std mode");
    return xTaskCreate(task, "mic", 3072, NULL, 5, NULL) == pdPASS ? ESP_OK : ESP_ERR_NO_MEM;
}

void mic_set(bool on) { wanted = on && rx; }

void mic_stop(void)
{
    mic_set(false);
    for (int i = 0; i < 30 && running; i++) {
        vTaskDelay(pdMS_TO_TICKS(10));
    }
}

float mic_rms(void) { return latest; }
