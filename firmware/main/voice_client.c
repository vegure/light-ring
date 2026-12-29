/* Half duplex, one HTTPS exchange per explicit key release. No connection at boot. */
#include "speaker.h"

#include <inttypes.h>
#include <stdatomic.h>
#include <stdio.h>
#include <string.h>
#include <strings.h>

#include "esp_check.h"
#include "esp_crt_bundle.h"
#include "esp_event.h"
#include "esp_http_client.h"
#include "esp_netif_sntp.h"
#include "esp_random.h"
#include "esp_timer.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/semphr.h"
#include "freertos/task.h"

static const char *TAG = "voice";
static atomic_bool connected;
static SemaphoreHandle_t radio_lock;
static bool radio_on; /* protected by radio_lock */
static char session[17];

static bool voice_configured(void)
{
    const char *url = CONFIG_LR_VOICE_URL;
    const char *token = CONFIG_LR_DEVICE_TOKEN;
    size_t ssid = strlen(CONFIG_LR_WIFI_SSID), pass = strlen(CONFIG_LR_WIFI_PASSWORD);
    return ssid > 0 && ssid <= 32 && pass >= 8 && pass <= 63 &&
           strncmp(url, "https://", 8) == 0 && strlen(url) > 16 &&
           strcmp(url + strlen(url) - 8, "/v1/talk") == 0 && !strpbrk(url, "@?# \r\n") &&
           strlen(token) >= 32 && strlen(token) <= 128 &&
           strspn(token, "0123456789abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ_-") == strlen(token);
}

bool voice_init(void)
{
    if (!voice_configured()) return false;
    radio_lock = xSemaphoreCreateMutex();
    return radio_lock != NULL;
}

static void got_ip(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    connected = true;
}

static esp_err_t init_station(void)
{
    ESP_RETURN_ON_ERROR(esp_netif_init(), TAG, "netif");
    ESP_RETURN_ON_ERROR(esp_event_loop_create_default(), TAG, "event loop");
    if (!esp_netif_create_default_wifi_sta()) return ESP_ERR_NO_MEM;
    wifi_init_config_t init = WIFI_INIT_CONFIG_DEFAULT();
    init.nvs_enable = 0;
    ESP_RETURN_ON_ERROR(esp_wifi_init(&init), TAG, "wifi");
    ESP_RETURN_ON_ERROR(esp_wifi_set_storage(WIFI_STORAGE_RAM), TAG, "storage");
    ESP_RETURN_ON_ERROR(esp_wifi_set_mode(WIFI_MODE_STA), TAG, "STA");
    wifi_config_t config = {
        .sta = {
            .ssid = CONFIG_LR_WIFI_SSID,
            .password = CONFIG_LR_WIFI_PASSWORD,
            .threshold.authmode = WIFI_AUTH_WPA2_PSK,
        },
    };
    ESP_RETURN_ON_ERROR(esp_wifi_set_config(WIFI_IF_STA, &config), TAG, "STA config");
    return esp_event_handler_register(IP_EVENT, IP_EVENT_STA_GOT_IP, got_ip, NULL);
}

void voice_disconnect(void)
{
    /* Also callable by the main loop while the worker is blocked in TLS.
     * The worker alone owns the HTTP handle and recording buffer. */
    if (!radio_lock) return;
    xSemaphoreTake(radio_lock, portMAX_DELAY);
    esp_err_t err = radio_on ? esp_wifi_stop() : ESP_OK;
    radio_on = err != ESP_OK && err != ESP_ERR_WIFI_NOT_INIT;
    xSemaphoreGive(radio_lock);
    if (err != ESP_OK) ESP_LOGW(TAG, "Wi-Fi stop: %s", esp_err_to_name(err));
}

static bool active(void)
{
    lr_audio_state state = speaker_state();
    return state == LR_AUDIO_WAITING || state == LR_AUDIO_SPEAKING;
}

static bool connect_station(void)
{
    /* Never register a second default interface if setup failed halfway. */
    static bool attempted, ready, clock_set;
    if (!attempted) {
        attempted = true;
        ready = init_station() == ESP_OK;
    }
    if (!ready) return false;
    /* Serialize startup against cancellation. Never hold across IP, SNTP or HTTPS waits. */
    xSemaphoreTake(radio_lock, portMAX_DELAY);
    connected = false;
    bool started = active() && !radio_on && esp_wifi_start() == ESP_OK;
    if (started) radio_on = true;
    bool connecting = started && active() && esp_wifi_connect() == ESP_OK;
    xSemaphoreGive(radio_lock);
    if (!connecting) return false;
    for (int i = 0; i < 120 && active() && !connected; ++i) {
        vTaskDelay(pdMS_TO_TICKS(100));
    }
    if (!connected || !active()) return false;
    if (!session[0]) {
        snprintf(session, sizeof(session), "%08" PRIx32 "%08" PRIx32, esp_random(), esp_random());
    }
    if (!clock_set) {
        esp_sntp_config_t sntp = ESP_NETIF_SNTP_DEFAULT_CONFIG("pool.ntp.org");
        if (esp_netif_sntp_init(&sntp) != ESP_OK) return false;
        for (int i = 0; i < 50 && active() && !clock_set; ++i) {
            clock_set = esp_netif_sntp_sync_wait(pdMS_TO_TICKS(200)) == ESP_OK;
        }
        esp_netif_sntp_deinit();
    }
    return active() && clock_set;
}

static esp_err_t check_type(esp_http_client_event_t *event)
{
    if (event->event_id == HTTP_EVENT_ON_HEADER && !strcasecmp(event->header_key, "Content-Type")) {
        *(bool *)event->user_data = !strcasecmp(event->header_value, "application/octet-stream");
    }
    return ESP_OK;
}

static bool transfer(esp_http_client_handle_t client, const uint8_t *body, size_t size, const bool *pcm)
{
    if (esp_http_client_set_header(client, "Authorization", "Bearer " CONFIG_LR_DEVICE_TOKEN) != ESP_OK ||
        esp_http_client_set_header(client, "X-Session", session) != ESP_OK ||
        esp_http_client_set_header(client, "Content-Type", "audio/basic") != ESP_OK ||
        !active() || esp_http_client_open(client, size) != ESP_OK) return false;
    while (size && active()) {
        int n = esp_http_client_write(client, (const char *)body, size < 1024 ? size : 1024);
        if (n <= 0) return false;
        size -= n;
        body += n;
    }
    if (!active() || esp_http_client_set_timeout_ms(client, 2000) != ESP_OK) return false;
    int64_t deadline = esp_timer_get_time() + 30000000;
    int64_t length;
    do {
        if (!active() || esp_timer_get_time() >= deadline) return false;
        length = esp_http_client_fetch_headers(client);
    } while (length == -ESP_ERR_HTTP_EAGAIN);
    if (esp_http_client_get_status_code(client) != 200 || !*pcm ||
        esp_http_client_is_chunked_response(client) || length <= 0 ||
        length > LR_REPLY_MAX_BYTES || (length & 1)) return false;

    /* Reassemble short TCP reads, including a split sample. No whole-response buffer. */
    int16_t chunk[480];
    deadline = esp_timer_get_time() + 30000000;
    while (length > 0) {
        size_t need = length < (int64_t)sizeof(chunk) ? (size_t)length : sizeof(chunk);
        for (size_t offset = 0; offset < need;) {
            if (!active() || esp_timer_get_time() >= deadline) return false;
            int n = esp_http_client_read(client, (char *)chunk + offset, need - offset);
            if (n <= 0) return false;
            offset += n;
        }
        if (!speaker_stream(chunk, need / 2)) return false;
        length -= need;
    }
    return esp_http_client_is_complete_data_received(client);
}

bool voice_exchange(const uint8_t *recording, size_t length)
{
    bool pcm = false, ok = false;
    if (radio_lock && active() && connect_station()) {
        esp_http_client_config_t config = {
            .url = CONFIG_LR_VOICE_URL,
            .method = HTTP_METHOD_POST,
            .timeout_ms = 7000,
            .disable_auto_redirect = true,
            .crt_bundle_attach = esp_crt_bundle_attach,
            .event_handler = check_type,
            .user_data = &pcm,
        };
        esp_http_client_handle_t client = esp_http_client_init(&config);
        if (client) {
            ok = transfer(client, recording, length, &pcm);
            esp_http_client_cleanup(client);
        }
    }
    voice_disconnect();
    return ok;
}
