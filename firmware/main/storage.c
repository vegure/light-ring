#include "drivers.h"

#include <string.h>

#include "esp_log.h"
#include "nvs.h"
#include "nvs_flash.h"

#define NAMESPACE "lr"
#define KEY "settings"

static const char *TAG = "storage";
static lr_settings stored;

void storage_init(void)
{
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        err = nvs_flash_erase();
        if (err == ESP_OK) {
            err = nvs_flash_init();
        }
    }
    if (err != ESP_OK) {
        ESP_LOGE(TAG, "init: %s", esp_err_to_name(err));
    }
}

bool storage_load(lr_settings *s)
{
    nvs_handle_t nvs;
    if (nvs_open(NAMESPACE, NVS_READONLY, &nvs) != ESP_OK) {
        return false;
    }
    size_t size = sizeof(*s);
    bool ok = nvs_get_blob(nvs, KEY, s, &size) == ESP_OK && size == sizeof(*s);
    nvs_close(nvs);
    if (ok) {
        stored = *s;
    }
    return ok;
}

bool storage_save(const lr_settings *s)
{
    if (memcmp(&stored, s, sizeof(*s)) == 0) {
        return true;
    }
    nvs_handle_t nvs;
    esp_err_t err = nvs_open(NAMESPACE, NVS_READWRITE, &nvs);
    if (err == ESP_OK) {
        err = nvs_set_blob(nvs, KEY, s, sizeof(*s));
        if (err == ESP_OK) {
            err = nvs_commit(nvs);
        }
        nvs_close(nvs);
    }
    if (err == ESP_OK) {
        memcpy(&stored, s, sizeof(*s));
    } else {
        ESP_LOGE(TAG, "save: %s", esp_err_to_name(err));
    }
    return err == ESP_OK;
}
