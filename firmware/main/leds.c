/* WS2812B chain on RMT, powered through a load switch. */
#include "drivers.h"

#include <string.h>

#include "board.h"
#include "driver/rmt_tx.h"
#include "esp_check.h"
#include "esp_rom_sys.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define RESOLUTION_HZ 10000000 /* 0.1 us */
#define RESET_US 300
#define POWER_ON_MS 5

static const char *TAG = "leds";
static rmt_channel_handle_t channel;
static rmt_encoder_handle_t encoder;
static uint8_t grb[LR_LED_COUNT * 3];
static bool powered;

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

    const rmt_bytes_encoder_config_t encoder_cfg = {
        .bit0 = {.level0 = 1, .duration0 = 3, .level1 = 0, .duration1 = 9},
        .bit1 = {.level0 = 1, .duration0 = 9, .level1 = 0, .duration1 = 3},
        .flags.msb_first = 1,
    };
    ESP_RETURN_ON_ERROR(rmt_new_bytes_encoder(&encoder_cfg, &encoder), TAG, "encoder");
    return rmt_enable(channel);
}

static void send(void)
{
    const rmt_transmit_config_t cfg = {0}; /* line stays low afterwards */
    if (rmt_transmit(channel, encoder, grb, sizeof(grb), &cfg) == ESP_OK) {
        rmt_tx_wait_all_done(channel, 20);
    }
}

void leds_off(void)
{
    if (!powered) {
        return;
    }
    memset(grb, 0, sizeof(grb));
    send();
    gpio_set_level(PIN_LED_EN, 0);
    powered = false;
}

void leds_show(const lr_rgb frame[LR_LED_COUNT])
{
    if (!channel) {
        return;
    }
    bool lit = false;
    for (int i = 0; i < LR_LED_COUNT; i++) {
        lit |= frame[i].r || frame[i].g || frame[i].b;
    }
    if (!lit) {
        leds_off();
        return;
    }
    if (!powered) {
        gpio_set_level(PIN_LED_EN, 1);
        vTaskDelay(pdMS_TO_TICKS(POWER_ON_MS));
        memset(grb, 0, sizeof(grb));
        send(); /* clear whatever the chain powered up with */
        esp_rom_delay_us(RESET_US);
        powered = true;
    }
    for (int i = 0; i < LR_LED_COUNT; i++) {
        grb[3 * i] = frame[i].g;
        grb[3 * i + 1] = frame[i].r;
        grb[3 * i + 2] = frame[i].b;
    }
    send();
}
