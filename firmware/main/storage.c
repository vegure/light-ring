#include "drivers.h"

#include <string.h>

#include "esp_log.h"
#include "nvs.h"
#include "nvs_flash.h"

#define NAMESPACE "lr"
#define KEY "settings"

static const char *TAG = "storage";
static lr_settings stored;

static bool writable;

void storage_init(void)
{
    /* Never turn a full partition or a version mismatch into a factory reset.
     * A fresh medium allowance must not result from an unreadable guard. */
    esp_err_t err = nvs_flash_init();
    writable = err == ESP_OK;
    if (!writable) ESP_LOGE(TAG, "NVS init: %s, preserving partition", esp_err_to_name(err));
}

void storage_load(lr_settings *s)
{
    lr_settings_default(s);
    nvs_handle_t nvs;
    esp_err_t err = writable ? nvs_open(NAMESPACE, NVS_READONLY, &nvs) : ESP_FAIL;
    if (err == ESP_OK) {
        size_t size = sizeof(stored);
        err = nvs_get_blob(nvs, KEY, &stored, &size);
        nvs_close(nvs);
        if (err == ESP_OK && size == sizeof(stored) &&
            stored.version >= 1 && stored.version <= LR_SETTINGS_VERSION &&
            stored.play < LR_PLAY_COUNT && stored.level < LR_BRIGHTNESS_LEVELS) {
            *s = stored;
            return;
        }
    }
    if (err == ESP_ERR_NVS_NOT_FOUND) return;
    ESP_LOGE(TAG, "settings unreadable or incompatible, staying low without overwriting");
    writable = false;
    s->level = 0;
    s->medium_cooling = 1;
}

bool storage_save(const lr_settings *s)
{
    if (!writable) return false;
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
