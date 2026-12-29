#pragma once

#include <stdbool.h>

/* v0.6.10, ADC1 at 6 dB. All inputs are calibrated millivolts at the ADC pin. */
int lr_vbat_from_adc_mv(int adc_mv);
bool lr_vbat_plausible(int vbat_mv);
/* CC connector voltage, preserving an ADC failure as -1. */
int lr_cc_from_adc_mv(int adc_mv);
/* Limits apply to each calibrated ADC sample, not just the average. */
#define LR_RT1_MIN_MV 80
#define LR_RT1_MAX_MV 1050
#define LR_RT2_MIN_MV 60
#define LR_RT2_MAX_MV 920

/* NCU15WF104D60RC with 249k pull-up and 150k in parallel with RT1. */
bool lr_ntc_from_adc_mv(int adc_mv, float *temp_c);
/* 3V3 -> R43 (18k) -> J6 -> 104NT-4-R025H42G -> J7 / GPIO5 -> R28 (10k) -> GND. */
bool lr_rt2_from_adc_mv(int adc_mv, float *temp_c);
