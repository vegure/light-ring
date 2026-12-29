/* Driver interfaces. Nothing here has run on real hardware yet. */
#pragma once

#include <stdbool.h>
#include <stdint.h>

#include "driver/i2c_master.h"
#include "esp_err.h"
#include "hal/adc_types.h"
#include "lr/app.h"

/* ADC1. Returns calibrated millivolts, or -1 if unavailable. */
esp_err_t adc_init(void);
int adc_read_mv(adc_channel_t channel);

/* Shared I2C bus at 400 kHz. */
esp_err_t i2c_bus_init(void);
esp_err_t i2c_bus_add(uint8_t address, i2c_master_dev_handle_t *dev);
esp_err_t i2c_write_reg(i2c_master_dev_handle_t dev, uint8_t reg, uint8_t value);
esp_err_t i2c_read_regs(i2c_master_dev_handle_t dev, uint8_t reg, uint8_t *data, size_t len);

/* LSM6DS3TR-C. Vectors are in chip axes. */
esp_err_t imu_init(void); /* starts in the active 104 Hz mode */
bool imu_read(lr_vec3 *accel_g, lr_vec3 *gyro_dps);
void imu_standby(void); /* low power accel, wake-up interrupt latched on INT1 */
void imu_power_down(void);
void imu_clear_interrupt(void);

/* MMC5603NJ, single shot: trigger, then read on a later tick. Chip axes, microtesla. */
esp_err_t mag_init(void);
void mag_trigger(void);
bool mag_read(lr_vec3 *ut);

/* WS2812B chain plus its power switch. */
esp_err_t leds_init(void);
/* Powers the LEDs only while the frame has something to show. */
bool leds_show(const lr_rgb frame[LR_LED_COUNT], lr_power_limit limit);
void leds_cut(void); /* urgent load shedding, skip the normal black frame */
void leds_off(void);

/* ICS-43434. The microphone clock runs only while enabled. */
esp_err_t mic_init(void);
void mic_set(bool on);
void mic_stop(void); /* blocks until the clock has stopped */
float mic_rms(void); /* latest block, 0 while off */

/* Optional parts, compiled according to Kconfig. None is used by the plays yet. */
void optional_init(void);
void optional_log(void);
bool touch_read(int pad, uint32_t *raw); /* pad 0 or 1 */
bool ltr303_read(uint16_t *visible_ir, uint16_t *ir);
bool max17048_read(int *cell_mv, float *soc_percent);
void haptic_set(bool on);

/* Settings in NVS. */
void storage_init(void);
void storage_load(lr_settings *s); /* defaults only for an absent record */
bool storage_save(const lr_settings *s); /* writes only if something changed */

/* Deep sleep and wake up. */
lr_wake power_wake_reason(void); /* may go straight back to sleep */
_Noreturn void power_sleep(lr_sleep kind);
