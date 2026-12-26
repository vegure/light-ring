#include "drivers.h"

#include "board.h"
#include "lr/sense.h"
#include "esp_adc/adc_cali_scheme.h"
#include "esp_adc/adc_oneshot.h"
#include "esp_check.h"
#include "esp_rom_sys.h"

#define SAMPLES 4
#define ATTEN ADC_ATTEN_DB_6 /* 0..1600 mV on the S3, including both mandatory thermistors */

static const char *TAG = "adc";
static adc_oneshot_unit_handle_t unit;
static adc_cali_handle_t cali;

esp_err_t adc_init(void)
{
    const adc_oneshot_unit_init_cfg_t unit_cfg = {.unit_id = ADC_UNIT_1};
    ESP_RETURN_ON_ERROR(adc_oneshot_new_unit(&unit_cfg, &unit), TAG, "unit");

    const adc_oneshot_chan_cfg_t chan_cfg = {.atten = ATTEN, .bitwidth = ADC_BITWIDTH_DEFAULT};
    const adc_channel_t channels[] = {ADC_CH_VBAT, ADC_CH_CC1, ADC_CH_CC2, ADC_CH_RT2, ADC_CH_RT1};
    for (size_t i = 0; i < sizeof(channels) / sizeof(channels[0]); i++) {
        ESP_RETURN_ON_ERROR(adc_oneshot_config_channel(unit, channels[i], &chan_cfg), TAG, "channel");
    }

    const adc_cali_curve_fitting_config_t cali_cfg = {
        .unit_id = ADC_UNIT_1,
        .atten = ATTEN,
        .bitwidth = ADC_BITWIDTH_DEFAULT,
    };
    return adc_cali_create_scheme_curve_fitting(&cali_cfg, &cali);
}

int adc_read_mv(adc_channel_t channel)
{
    if (!cali) {
        return -1;
    }
    /* Discard the first conversion after a channel switch. CC branches have
     * ~50 us RC, so allow the 1 nF capacitor to recover between samples. */
    int raw, sum = 0;
    if (adc_oneshot_read(unit, channel, &raw) != ESP_OK) {
        return -1;
    }
    for (int i = 0; i < SAMPLES; i++) {
        if (channel == ADC_CH_CC1 || channel == ADC_CH_CC2) {
            esp_rom_delay_us(200);
        }
        int mv;
        if (adc_oneshot_read(unit, channel, &raw) != ESP_OK || adc_cali_raw_to_voltage(cali, raw, &mv) != ESP_OK ||
            mv < 0 || mv > 1600) {
            return -1;
        }
        /* An intermittent short/open must not average into a believable temperature. */
        if ((channel == ADC_CH_RT1 && (mv < LR_RT1_MIN_MV || mv > LR_RT1_MAX_MV)) ||
            (channel == ADC_CH_RT2 && (mv < LR_RT2_MIN_MV || mv > LR_RT2_MAX_MV))) {
            return -1;
        }
        sum += mv;
    }
    return sum / SAMPLES;
}
