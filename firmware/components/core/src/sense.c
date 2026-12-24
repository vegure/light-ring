#include "lr/sense.h"

#include <math.h>

#define SUPPLY_MV 3300.0f
#define NTC_PULLUP_OHM 10000.0f
#define NTC_R25_OHM 10000.0f
#define NTC_BETA 3380.0f

int lr_vbat_from_adc_mv(int adc_mv)
{
    return adc_mv * 2;
}

bool lr_vbat_plausible(int vbat_mv)
{
    return vbat_mv > 2000 && vbat_mv < 4600;
}

bool lr_ntc_from_adc_mv(int adc_mv, float *temp_c)
{
    if (adc_mv < 100 || adc_mv > 3100) {
        return false;
    }
    float r = NTC_PULLUP_OHM * adc_mv / (SUPPLY_MV - adc_mv);
    *temp_c = 1.0f / (1.0f / 298.15f + logf(r / NTC_R25_OHM) / NTC_BETA) - 273.15f;
    return true;
}
