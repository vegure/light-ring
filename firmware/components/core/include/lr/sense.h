#pragma once

#include <stdbool.h>

/* VBAT_SENSE sits behind a 1M/1M divider. */
int lr_vbat_from_adc_mv(int adc_mv);
bool lr_vbat_plausible(int vbat_mv);
/* Board NTC (NCP15XH103F03RC). Assumes 10k pull-up to 3V3 and NTC to GND, which the schematic must
 * confirm. Returns false for an open or shorted sensor. */
bool lr_ntc_from_adc_mv(int adc_mv, float *temp_c);
