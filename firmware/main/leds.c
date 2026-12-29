/* WS2812B chain on RMT, powered through a load switch. */
#include "drivers.h"

#include <string.h>

#include "board.h"
#include "driver/rmt_tx.h"
#include "esp_check.h"
#include "esp_log.h"
#include "esp_rom_sys.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define RESOLUTION_HZ 20000000 /* 50 ns per tick */
#define RESET_US 300
#define POWER_ON_MS 5

static const char *TAG = "leds";
static rmt_channel_handle_t channel;
static rmt_encoder_handle_t encoder;
static uint8_t grb[LR_LED_COUNT * 3];
static bool ready, powered;

esp_err_t leds_init(void)
{
    const rmt_tx_channel_config_t channel_cfg = {
        .gpio_num = PIN_LED_DATA,
        .clk_src = RMT_CLK_SRC_DEFAULT,
        .resolution_hz = RESOLUTION_HZ,
        .mem_block_symbols = 1024,
        .trans_queue_depth = 1,
        .flags.with_dma = true,
    };
    ESP_RETURN_ON_ERROR(rmt_new_tx_channel(&channel_cfg, &channel), TAG, "channel");

    /* C52917434 WS2812B-2020-V6 V1.4 p.5: 300/950 ns and 650/600 ns. */
    const rmt_bytes_encoder_config_t encoder_cfg = {
        .bit0 = {.level0 = 1, .duration0 = 6, .level1 = 0, .duration1 = 19},
        .bit1 = {.level0 = 1, .duration0 = 13, .level1 = 0, .duration1 = 12},
        .flags.msb_first = 1,
    };
    ESP_RETURN_ON_ERROR(rmt_new_bytes_encoder(&encoder_cfg, &encoder), TAG, "encoder");
    ESP_RETURN_ON_ERROR(rmt_enable(channel), TAG, "enable");
    ready = true;
    return ESP_OK;
}

static bool send(void)
{
    const rmt_transmit_config_t cfg = {.flags.eot_level = 0};
    esp_err_t err = rmt_transmit(channel, encoder, grb, sizeof(grb), &cfg);
    if (err == ESP_OK) {
        err = rmt_tx_wait_all_done(channel, 20);
    }
    if (err != ESP_OK) {
        /* DMA may still own grb. Stop driving and never reuse the buffer after a timeout. */
        ready = false;
        rmt_disable(channel);
        ESP_LOGE(TAG, "LED transmission failed (%s), disabled until reboot", esp_err_to_name(err));
    }
    esp_rom_delay_us(RESET_US); /* latch even the last black frame before disconnecting VLED */
    if (!ready) {
        gpio_set_level(PIN_LED_EN, 0);
        powered = false;
    }
    return ready;
}

void leds_cut(void)
{
    /* The main loop is the sole caller. Each synchronous transfer has
     * already returned DATA low via eot_level before we can get here. */
    gpio_set_level(PIN_LED_EN, 0);
    powered = false;
}

void leds_off(void)
{
    if (!powered) {
        return;
    }
    memset(grb, 0, sizeof(grb));
    send();
    leds_cut();
}

bool leds_show(const lr_rgb frame[LR_LED_COUNT], lr_power_limit limit)
{
    if (!ready) {
        return false;
    }
    uint32_t current = lr_frame_current_ma(frame);
    if (limit.shutdown || !limit.cap_ma || current > limit.cap_ma) {
        leds_cut();
        return current == 0; /* reject a stale or over-budget frame */
    }
    if (!current) {
        leds_off();
        return ready;
    }
    if (!powered) {
        gpio_set_level(PIN_LED_EN, 1);
        vTaskDelay(pdMS_TO_TICKS(POWER_ON_MS));
        memset(grb, 0, sizeof(grb));
        if (!send()) { /* clear whatever the chain powered up with */
            return false;
        }
        powered = true;
    }
    for (int i = 0; i < LR_LED_COUNT; i++) {
        grb[3 * i] = frame[i].g;
        grb[3 * i + 1] = frame[i].r;
        grb[3 * i + 2] = frame[i].b;
    }
    return send();
}
