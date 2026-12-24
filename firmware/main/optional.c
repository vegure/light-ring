/*
 * Optional parts (not fitted on the first board). Register use of the LTR-303 and MAX17048 has not
 * been checked against their datasheets.
 */
#include "drivers.h"

#include "board.h"
#include "esp_log.h"
#include "sdkconfig.h"

#if CONFIG_LR_HAS_TOUCH
#include "driver/touch_sens.h"
#endif

static const char *TAG = "optional";

#if CONFIG_LR_HAS_TOUCH
static touch_channel_handle_t pads[2];

static esp_err_t touch_init(void)
{
    static touch_sensor_sample_config_t sample[] = {
        TOUCH_SENSOR_V2_DEFAULT_SAMPLE_CONFIG(500, TOUCH_VOLT_LIM_L_0V5, TOUCH_VOLT_LIM_H_2V2),
    };
    const touch_sensor_config_t cfg = TOUCH_SENSOR_DEFAULT_BASIC_CONFIG(1, sample);
    const touch_channel_config_t chan_cfg = {
        .active_thresh = {2000},
        .charge_speed = TOUCH_CHARGE_SPEED_7,
        .init_charge_volt = TOUCH_INIT_CHARGE_VOLT_DEFAULT,
    };
    const touch_sensor_filter_config_t filter = TOUCH_SENSOR_DEFAULT_FILTER_CONFIG();
    touch_sensor_handle_t sensor;

    esp_err_t err = touch_sensor_new_controller(&cfg, &sensor);
    /* on the S3, touch channel n is GPIO n */
    for (int i = 0; i < 2 && err == ESP_OK; i++) {
        err = touch_sensor_new_channel(sensor, 8 + i, &chan_cfg, &pads[i]);
    }
    if (err == ESP_OK) {
        err = touch_sensor_config_filter(sensor, &filter);
    }
    if (err == ESP_OK) {
        err = touch_sensor_enable(sensor);
    }
    return err == ESP_OK ? touch_sensor_start_continuous_scanning(sensor) : err;
}
#endif

#if CONFIG_LR_HAS_LTR303
static i2c_master_dev_handle_t light;
#endif
#if CONFIG_LR_HAS_MAX17048
static i2c_master_dev_handle_t gauge;
#endif

void optional_init(void)
{
#if CONFIG_LR_HAS_TOUCH
    esp_err_t err = touch_init();
    if (err != ESP_OK) {
        ESP_LOGW(TAG, "touch: %s", esp_err_to_name(err));
    }
#endif
#if CONFIG_LR_HAS_LTR303
    if (i2c_bus_add(0x29, &light) != ESP_OK || i2c_write_reg(light, 0x80, 0x01) != ESP_OK) {
        ESP_LOGW(TAG, "LTR-303 not found");
    }
#endif
#if CONFIG_LR_HAS_MAX17048
    if (i2c_bus_add(0x36, &gauge) != ESP_OK) {
        ESP_LOGW(TAG, "MAX17048 not found");
    }
#endif
}

int fsr_read_mv(void)
{
#if CONFIG_LR_HAS_FSR
    return adc_read_mv(ADC_CH_FSR);
#else
    return -1;
#endif
}

bool touch_read(int pad, uint32_t *raw)
{
#if CONFIG_LR_HAS_TOUCH
    return pad >= 0 && pad < 2 && pads[pad] &&
           touch_channel_read_data(pads[pad], TOUCH_CHAN_DATA_TYPE_SMOOTH, raw) == ESP_OK;
#else
    (void)pad;
    (void)raw;
    return false;
#endif
}

bool ltr303_read(uint16_t *visible_ir, uint16_t *ir)
{
#if CONFIG_LR_HAS_LTR303
    uint8_t d[4]; /* CH1 (infrared) comes first and both must be read together */
    if (i2c_read_regs(light, 0x88, d, sizeof(d)) != ESP_OK) {
        return false;
    }
    *ir = d[0] | (d[1] << 8);
    *visible_ir = d[2] | (d[3] << 8);
    return true;
#else
    (void)visible_ir;
    (void)ir;
    return false;
#endif
}

bool max17048_read(int *cell_mv, float *soc_percent)
{
#if CONFIG_LR_HAS_MAX17048
    uint8_t v[2], s[2];
    if (i2c_read_regs(gauge, 0x02, v, 2) != ESP_OK || i2c_read_regs(gauge, 0x04, s, 2) != ESP_OK) {
        return false;
    }
    *cell_mv = (int)(((v[0] << 8) | v[1]) * 0.078125f);
    *soc_percent = ((s[0] << 8) | s[1]) / 256.0f;
    return true;
#else
    (void)cell_mv;
    (void)soc_percent;
    return false;
#endif
}

void haptic_set(bool on)
{
#if CONFIG_LR_HAS_HAPTIC
    gpio_set_level(PIN_HAPTIC, on);
#else
    (void)on;
#endif
}

void optional_log(void)
{
    uint32_t touch = 0;
    uint16_t visible = 0, ir = 0;
    int mv = 0;
    float soc = 0;
    if (fsr_read_mv() >= 0) {
        ESP_LOGD(TAG, "fsr %d mV", fsr_read_mv());
    }
    if (touch_read(0, &touch)) {
        ESP_LOGD(TAG, "touch1 %u", (unsigned)touch);
    }
    if (ltr303_read(&visible, &ir)) {
        ESP_LOGD(TAG, "light %u / %u", visible, ir);
    }
    if (max17048_read(&mv, &soc)) {
        ESP_LOGD(TAG, "gauge %d mV %.0f%%", mv, soc);
    }
}
