/* Deep sleep (docs/system-design.md 5.3 and 6). */
#include "drivers.h"

#include "board.h"
#include "esp_attr.h"
#include "esp_log.h"
#include "esp_sleep.h"
#include "esp_system.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "speaker.h"

#define KEY_RELEASE_MS 50

static const char *TAG = "sleep";
static RTC_DATA_ATTR lr_sleep last_sleep;

static _Noreturn void enter(lr_sleep kind)
{
    uint64_t mask = 1ULL << PIN_KEY;
    if (kind == LR_SLEEP_STANDBY) {
        /* a pending interrupt would wake the chip immediately */
        for (int i = 0; i < 5 && gpio_get_level(PIN_IMU_INT1) == 0; i++) {
            vTaskDelay(pdMS_TO_TICKS(100));
            imu_clear_interrupt();
        }
        if (gpio_get_level(PIN_IMU_INT1) == 1) {
            mask |= 1ULL << PIN_IMU_INT1;
        } else {
            ESP_LOGW(TAG, "IMU interrupt stuck low, only the key will wake");
        }
    }

    last_sleep = kind;
    gpio_set_level(PIN_LED_EN, 0);
    gpio_set_level(PIN_LED_DATA, 0);
    gpio_hold_en(PIN_LED_EN);
    gpio_hold_en(PIN_LED_DATA);
    ESP_ERROR_CHECK(esp_sleep_pd_config(ESP_PD_DOMAIN_RTC_PERIPH, ESP_PD_OPTION_ON));
    ESP_ERROR_CHECK(esp_sleep_enable_ext1_wakeup_io(mask, ESP_EXT1_WAKEUP_ANY_LOW));
    esp_deep_sleep_start();
}

_Noreturn void power_sleep(lr_sleep kind)
{
    /* Also runs before speaker_init() after a brownout. R53 takes over when
     * GPIO47 floats in deep sleep. Avoid holding unrelated digital outputs. */
#ifdef CONFIG_LR_SPEAKER
    speaker_sleep();
#else
    gpio_set_level(PIN_SPK_SD, 0);
#endif
    board_charger_set((lr_charger_pins){0}); /* USB100, also while waiting for key release */
    leds_off();
    mic_stop();
    if (kind == LR_SLEEP_STANDBY) {
        imu_standby();
    } else {
        imu_power_down();
    }
    /* the key is a wake source: wait until it has been released for a moment */
    for (int released = 0; released < KEY_RELEASE_MS; released += 10) {
        if (board_key_down()) {
            released = 0;
        }
        vTaskDelay(pdMS_TO_TICKS(10));
    }
    if (kind == LR_SLEEP_STANDBY) {
        imu_clear_interrupt(); /* drop motion caused by handling the key */
    }
    enter(kind);
}

lr_wake power_wake_reason(void)
{
    /* a brown-out means the battery cannot carry the load: stay off instead of boot looping */
    if (esp_reset_reason() == ESP_RST_BROWNOUT) {
        ESP_LOGW(TAG, "brown-out, staying off");
        power_sleep(LR_SLEEP_OFF);
    }
    if (!(esp_sleep_get_wakeup_causes() & (1u << ESP_SLEEP_WAKEUP_EXT1))) {
        return LR_WAKE_COLD;
    }
    if (esp_sleep_get_ext1_wakeup_status() & (1ULL << PIN_KEY)) {
        return last_sleep == LR_SLEEP_OFF ? LR_WAKE_KEY_FROM_OFF : LR_WAKE_KEY_FROM_STANDBY;
    }
    return LR_WAKE_MOTION;
}
