/* MMC5603NJ */
#include "drivers.h"

#include "esp_check.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define ADDRESS 0x30
#define XOUT0 0x00
#define STATUS1 0x18
#define CTRL0 0x1B
#define CTRL1 0x1C
#define PRODUCT_ID 0x39

#define ZERO 524288
#define UT_PER_LSB (100.0f / 16384)

static const char *TAG = "mag";
static i2c_master_dev_handle_t dev;

esp_err_t mag_init(void)
{
    ESP_RETURN_ON_ERROR(i2c_bus_add(ADDRESS, &dev), TAG, "not found");
    uint8_t id = 0;
    ESP_RETURN_ON_ERROR(i2c_read_regs(dev, PRODUCT_ID, &id, 1), TAG, "id");
    ESP_RETURN_ON_FALSE(id == 0x10, ESP_ERR_NOT_FOUND, TAG, "unexpected id 0x%02x", id);
    ESP_RETURN_ON_ERROR(i2c_write_reg(dev, CTRL1, 0x80), TAG, "reset");
    vTaskDelay(pdMS_TO_TICKS(20));
    return i2c_write_reg(dev, CTRL1, 0x00); /* 6.6 ms measurement */
}

void mag_trigger(void)
{
    i2c_write_reg(dev, CTRL0, 0x21); /* one measurement with automatic set/reset */
}

bool mag_read(lr_vec3 *ut)
{
    uint8_t status = 0, d[9];
    if (i2c_read_regs(dev, STATUS1, &status, 1) != ESP_OK || !(status & 0x40) ||
        i2c_read_regs(dev, XOUT0, d, sizeof(d)) != ESP_OK) {
        return false;
    }
    float v[3];
    for (int i = 0; i < 3; i++) {
        int32_t raw = (d[2 * i] << 12) | (d[2 * i + 1] << 4) | (d[6 + i] >> 4);
        v[i] = (raw - ZERO) * UT_PER_LSB;
    }
    *ut = lr_v3(v[0], v[1], v[2]);
    return true;
}
