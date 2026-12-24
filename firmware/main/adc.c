#include "drivers.h"

#include "board.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_check.h"

#define SAMPLES 4

static const char *TAG = "adc";
static adc_oneshot_unit_handle_t unit;
static adc_cali_handle_t cali;

esp_err_t adc_init(void)
{
    const adc_oneshot_unit_init_cfg_t unit_cfg = {.unit_id = ADC_UNIT_1};
    ESP_RETURN_ON_ERROR(adc_oneshot_new_unit(&unit_cfg, &unit), TAG, "unit");

    const adc_oneshot_chan_cfg_t chan_cfg = {.atten = ADC_ATTEN_DB_12, .bitwidth = ADC_BITWIDTH_DEFAULT};
    const adc_channel_t channels[] = {ADC_CH_VBAT, ADC_CH_CC1, ADC_CH_CC2, ADC_CH_FSR, ADC_CH_NTC};
    for (size_t i = 0; i < sizeof(channels) / sizeof(channels[0]); i++) {
        ESP_RETURN_ON_ERROR(adc_oneshot_config_channel(unit, channels[i], &chan_cfg), TAG, "channel");
    }

    const adc_cali_curve_fitting_config_t cali_cfg = {
        .unit_id = ADC_UNIT_1,
        .atten = ADC_ATTEN_DB_12,
        .bitwidth = ADC_BITWIDTH_DEFAULT,
    };
    return adc_cali_create_scheme_curve_fitting(&cali_cfg, &cali);
}

int adc_read_mv(adc_channel_t channel)
{
    if (!cali) {
        return -1;
    }
    int sum = 0;
    for (int i = 0; i < SAMPLES; i++) {
        int raw, mv;
        if (adc_oneshot_read(unit, channel, &raw) != ESP_OK || adc_cali_raw_to_voltage(cali, raw, &mv) != ESP_OK) {
            return -1;
        }
        sum += mv;
    }
    return sum / SAMPLES;
}
