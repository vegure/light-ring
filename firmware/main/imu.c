/* LSM6DS3TR-C */
#include "drivers.h"

#include "esp_check.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define ADDRESS 0x6A
#define WHO_AM_I 0x0F
#define CTRL1_XL 0x10
#define CTRL2_G 0x11
#define CTRL3_C 0x12
#define CTRL6_C 0x15
#define WAKE_UP_SRC 0x1B
#define OUTX_L_G 0x22
#define TAP_CFG 0x58
#define WAKE_UP_THS 0x5B
#define WAKE_UP_DUR 0x5C
#define MD1_CFG 0x5E

#define G_PER_LSB 0.000122f /* +-4 g */
#define DPS_PER_LSB 0.070f  /* +-2000 dps */
#define WAKE_THRESHOLD 2    /* 2 x 62.5 mg; tune on hardware */

static const char *TAG = "imu";
static i2c_master_dev_handle_t dev;

esp_err_t imu_init(void)
{
    ESP_RETURN_ON_ERROR(i2c_bus_add(ADDRESS, &dev), TAG, "not found");
    uint8_t id = 0;
    ESP_RETURN_ON_ERROR(i2c_read_regs(dev, WHO_AM_I, &id, 1), TAG, "id");
    ESP_RETURN_ON_FALSE(id == 0x6A, ESP_ERR_NOT_FOUND, TAG, "unexpected id 0x%02x", id);

    ESP_RETURN_ON_ERROR(i2c_write_reg(dev, CTRL3_C, 0x01), TAG, "reset");
    vTaskDelay(pdMS_TO_TICKS(20));
    /* BDU, interrupt active low (shares the ext1 wake level with the key), auto increment */
    ESP_RETURN_ON_ERROR(i2c_write_reg(dev, CTRL3_C, 0x64), TAG, "ctrl3");
    ESP_RETURN_ON_ERROR(i2c_write_reg(dev, CTRL1_XL, 0x48), TAG, "accel"); /* 104 Hz, +-4 g */
    return i2c_write_reg(dev, CTRL2_G, 0x4C);                              /* 104 Hz, +-2000 dps */
}

static float axis(const uint8_t *p, float scale) { return (int16_t)(p[0] | (p[1] << 8)) * scale; }

bool imu_read(lr_vec3 *accel_g, lr_vec3 *gyro_dps)
{
    uint8_t d[12];
    if (i2c_read_regs(dev, OUTX_L_G, d, sizeof(d)) != ESP_OK) {
        return false;
    }
    *gyro_dps = lr_v3(axis(d, DPS_PER_LSB), axis(d + 2, DPS_PER_LSB), axis(d + 4, DPS_PER_LSB));
    *accel_g = lr_v3(axis(d + 6, G_PER_LSB), axis(d + 8, G_PER_LSB), axis(d + 10, G_PER_LSB));
    return true;
}

void imu_standby(void)
{
    i2c_write_reg(dev, CTRL2_G, 0x00);
    i2c_write_reg(dev, CTRL6_C, 0x10);  /* accelerometer low power */
    i2c_write_reg(dev, CTRL1_XL, 0x18); /* 12.5 Hz, +-4 g */
    i2c_write_reg(dev, WAKE_UP_THS, WAKE_THRESHOLD);
    i2c_write_reg(dev, WAKE_UP_DUR, 0x00);
    i2c_write_reg(dev, TAP_CFG, 0x81); /* interrupts enabled, latched, slope filter */
    vTaskDelay(pdMS_TO_TICKS(200));    /* let the filter settle before routing the event */
    imu_clear_interrupt();
    i2c_write_reg(dev, MD1_CFG, 0x20); /* wake-up on INT1 */
}

void imu_power_down(void)
{
    i2c_write_reg(dev, MD1_CFG, 0x00);
    i2c_write_reg(dev, TAP_CFG, 0x00);
    i2c_write_reg(dev, CTRL2_G, 0x00);
    i2c_write_reg(dev, CTRL1_XL, 0x00);
}

void imu_clear_interrupt(void)
{
    uint8_t source;
    i2c_read_regs(dev, WAKE_UP_SRC, &source, 1);
}
