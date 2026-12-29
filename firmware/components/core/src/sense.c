#include "lr/sense.h"

#include <math.h>

#define SUPPLY_MV 3300.0f
#define ADC_MAX_MV 1600
#define NTC_PULLUP_OHM 249000.0f
#define NTC_SHUNT_OHM 150000.0f
#define NTC_R25_OHM 100000.0f
#define NTC_BETA 4250.0f /* Murata B25/50 */

int lr_vbat_from_adc_mv(int adc_mv)
{
    /* R24/R25 = 249k/100k on assembly D. Both assemblies use 3.49. Round to the nearest mV. */
    return adc_mv < 0 || adc_mv > ADC_MAX_MV ? -1 : (adc_mv * 349 + 50) / 100;
}

int lr_cc_from_adc_mv(int adc_mv)
{
    /* Independent of the Type-C Rd, each ADC branch uses 100k / 100k. */
    return adc_mv < 0 || adc_mv > ADC_MAX_MV ? -1 : adc_mv * 2;
}

bool lr_vbat_plausible(int vbat_mv)
{
    return vbat_mv > 2000 && vbat_mv < 4600;
}

bool lr_ntc_from_adc_mv(int adc_mv, float *temp_c)
{
    /* RT1 open is ~1241 mV, or >=1113 mV at 3 V with 1% resistors.
     * Leave margin for ADC error and leakage. A short gives zero. */
    if (adc_mv < LR_RT1_MIN_MV || adc_mv > LR_RT1_MAX_MV) {
        return false;
    }
    float parallel = NTC_PULLUP_OHM * adc_mv / (SUPPLY_MV - adc_mv);
    float r = parallel * NTC_SHUNT_OHM / (NTC_SHUNT_OHM - parallel);
    *temp_c = 1.0f / (1.0f / 298.15f + logf(r / NTC_R25_OHM) / NTC_BETA) - 273.15f;
    return true;
}

bool lr_rt2_from_adc_mv(int adc_mv, float *temp_c)
{
    /* Open: 0 mV. Short across J6/J7: ~1179 mV nominal, >1057 mV
     * for 3.0 V and 1% resistors before ADC error. Hotter means higher ADC. */
    if (adc_mv < LR_RT2_MIN_MV || adc_mv > LR_RT2_MAX_MV) {
        return false;
    }
    float r = SUPPLY_MV * 10000.0f / adc_mv - (18000.0f + 10000.0f);
    /* SEMITEC 104NT-4-R025H42G, Rst column, 2013-05-24 (see README).
     * A fixed B25/85 is less accurate at our switching points. */
    static const struct { float c, ohm; } curve[] = {
        {-10, 623200}, {-5, 467600}, {0, 354600}, {5, 270800}, {10, 208800},
        {15, 162100}, {20, 126900}, {25, 100000}, {30, 79330}, {35, 63320},
        {40, 50900}, {43, 44750}, {45, 41130}, {50, 33450}, {55, 27340},
        {60, 22480}, {65, 18570}, {70, 15430}, {75, 12880}, {80, 10800},
        {85, 9094}, {90, 7690},
    };
    if (r > curve[0].ohm) {
        return false;
    }
    for (unsigned i = 1; i < sizeof(curve) / sizeof(curve[0]); ++i) {
        if (r >= curve[i].ohm) {
            float fraction = logf(r / curve[i - 1].ohm) / logf(curve[i].ohm / curve[i - 1].ohm);
            *temp_c = curve[i - 1].c + fraction * (curve[i].c - curve[i - 1].c);
            return true;
        }
    }
    return false;
}
