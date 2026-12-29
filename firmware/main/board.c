#include "board.h"

static void output(gpio_num_t pin, int level)
{
    /* latch the level before driving, then release a hold left over from deep sleep */
    gpio_set_level(pin, level);
    gpio_set_direction(pin, GPIO_MODE_OUTPUT);
    gpio_set_level(pin, level);
    gpio_hold_dis(pin);
}

static void input(gpio_num_t pin, gpio_pull_mode_t pull)
{
    gpio_reset_pin(pin);
    gpio_set_direction(pin, GPIO_MODE_INPUT);
    gpio_set_pull_mode(pin, pull);
}

void board_init(void)
{
    /* U15 runs from VSYS. Assert shutdown before touching any I2S pin. */
    output(PIN_SPK_SD, 0);
    output(PIN_SPK_BCLK, 0);
    output(PIN_SPK_WS, 0);
    output(PIN_SPK_DOUT, 0);
    output(PIN_LED_EN, 0);
    output(PIN_LED_DATA, 0);
    output(PIN_CHG_EN1, 0);
    output(PIN_CHG_EN2, 0);
    output(PIN_HAPTIC, 0);
    input(PIN_KEY, GPIO_FLOATING);
    input(PIN_IMU_INT1, GPIO_FLOATING);
    input(PIN_PGOOD, GPIO_PULLUP_ONLY);
    input(PIN_CHG_STAT, GPIO_PULLUP_ONLY);
}

bool board_key_down(void) { return gpio_get_level(PIN_KEY) == 0; }
bool board_power_good(void) { return gpio_get_level(PIN_PGOOD) == 0; }
bool board_charging(void) { return gpio_get_level(PIN_CHG_STAT) == 0; }

void board_charger_set(lr_charger_pins pins)
{
    gpio_set_level(PIN_CHG_EN1, pins.en1);
    gpio_set_level(PIN_CHG_EN2, pins.en2);
}
