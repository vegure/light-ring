#pragma once

#include <stdbool.h>

#include "driver/gpio.h"
#include "hal/adc_types.h"
#include "lr/power.h"

/* docs/system-design.md section 6 */
#define PIN_KEY GPIO_NUM_7 /* active low, external 100k pull-up */
#define PIN_LED_DATA GPIO_NUM_10
#define PIN_LED_EN GPIO_NUM_11 /* external pull-down: LEDs are unpowered by default */
#define PIN_I2S_SCK GPIO_NUM_12
#define PIN_I2S_WS GPIO_NUM_13
#define PIN_I2S_SD GPIO_NUM_14
#define PIN_I2C_SDA GPIO_NUM_15
#define PIN_I2C_SCL GPIO_NUM_16
#define PIN_IMU_INT1 GPIO_NUM_17 /* active low */
#define PIN_CHG_STAT GPIO_NUM_18
#define PIN_PGOOD GPIO_NUM_21
#define PIN_CHG_EN1 GPIO_NUM_33
#define PIN_CHG_EN2 GPIO_NUM_34
#define PIN_HAPTIC GPIO_NUM_35

#define ADC_CH_VBAT ADC_CHANNEL_0 /* GPIO1 */
#define ADC_CH_CC1 ADC_CHANNEL_1  /* GPIO2 */
#define ADC_CH_CC2 ADC_CHANNEL_3  /* GPIO4 */
#define ADC_CH_RT2 ADC_CHANNEL_4  /* GPIO5, mandatory J6/J7 thermistor */
#define ADC_CH_RT1 ADC_CHANNEL_5  /* GPIO6 */

/* The onboard amp shares J12 pads 5..8 in every build, including stock. */
#define PIN_SPK_BCLK GPIO_NUM_36
#define PIN_SPK_WS GPIO_NUM_37
#define PIN_SPK_DOUT GPIO_NUM_38
#define PIN_SPK_SD GPIO_NUM_47 /* low = shutdown, R53 holds SD_MODE low when GPIO47 floats */

/* Amplifier shut down, LEDs unpowered, charger at USB100, motor off. */
void board_init(void);
bool board_key_down(void);
/* Both assume the BQ24074 open drain outputs pull low when active. */
bool board_power_good(void);
bool board_charging(void);
void board_charger_set(lr_charger_pins pins);
