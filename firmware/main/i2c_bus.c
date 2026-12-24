#include "drivers.h"

#include "board.h"

#define TIMEOUT_MS 10

static i2c_master_bus_handle_t bus;

esp_err_t i2c_bus_init(void)
{
    const i2c_master_bus_config_t cfg = {
        .i2c_port = I2C_NUM_0,
        .sda_io_num = PIN_I2C_SDA,
        .scl_io_num = PIN_I2C_SCL,
        .clk_source = I2C_CLK_SRC_DEFAULT,
        .glitch_ignore_cnt = 7,
    };
    return i2c_new_master_bus(&cfg, &bus);
}

esp_err_t i2c_bus_add(uint8_t address, i2c_master_dev_handle_t *dev)
{
    const i2c_device_config_t cfg = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7,
        .device_address = address,
        .scl_speed_hz = 400000,
    };
    if (!bus) {
        return ESP_ERR_INVALID_STATE;
    }
    esp_err_t err = i2c_master_probe(bus, address, TIMEOUT_MS);
    return err == ESP_OK ? i2c_master_bus_add_device(bus, &cfg, dev) : err;
}

esp_err_t i2c_write_reg(i2c_master_dev_handle_t dev, uint8_t reg, uint8_t value)
{
    if (!dev) {
        return ESP_ERR_INVALID_STATE;
    }
    const uint8_t data[] = {reg, value};
    return i2c_master_transmit(dev, data, sizeof(data), TIMEOUT_MS);
}

esp_err_t i2c_read_regs(i2c_master_dev_handle_t dev, uint8_t reg, uint8_t *data, size_t len)
{
    if (!dev) {
        return ESP_ERR_INVALID_STATE;
    }
    return i2c_master_transmit_receive(dev, &reg, 1, data, len, TIMEOUT_MS);
}
