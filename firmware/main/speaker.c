/* One worker owns I2S1 and the network. The main loop can mute SD_MODE immediately. */
#include "speaker.h"

#include <stdatomic.h>
#include <string.h>

#include "board.h"
#include "driver/i2s_std.h"
#include "esp_check.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

#define DMA_FRAMES (LR_SPEAKER_RATE / 200) /* 5 ms */
#define DMA_COUNT 4
static const char *TAG = "speaker";
static i2s_chan_handle_t tx;
static TaskHandle_t worker;
static _Atomic(lr_audio_state) state;
static portMUX_TYPE gate = portMUX_INITIALIZER_UNLOCKED;
static bool playing; /* only accessed by worker */
static int16_t previous;
extern const int16_t mode_start[] asm("_binary_mode_pcm_start");
extern const int16_t mode_end[] asm("_binary_mode_pcm_end");
extern const int16_t level_start[] asm("_binary_level_pcm_start");
extern const int16_t level_end[] asm("_binary_level_pcm_end");

lr_audio_state speaker_state(void) { return state; }

#ifdef CONFIG_LR_VOICE
static uint8_t recording[LR_TALK_MAX_BYTES];
static size_t recorded;
static lr_voice_filter filter;
static unsigned discard;

/* Never retain the music meter's old samples. Drop 112 ms including any in-flight block. */
void speaker_capture(const int32_t *slots, size_t count)
{
    if (state != LR_AUDIO_RECORDING || count != 512) return;
    portENTER_CRITICAL(&gate);
    bool skip = discard != 0;
    if (skip) discard--;
    portEXIT_CRITICAL(&gate);
    if (skip) {
        memset(&filter, 0, sizeof(filter));
        return;
    }
    uint8_t block[128];
    for (size_t i = 0; i < sizeof(block); i++) {
        block[i] = lr_voice_sample(&filter, slots + 4 * i);
    }
    portENTER_CRITICAL(&gate);
    if (state == LR_AUDIO_RECORDING && !discard && recorded + sizeof(block) <= sizeof(recording)) {
        memcpy(recording + recorded, block, sizeof(block));
        recorded += sizeof(block);
    }
    portEXIT_CRITICAL(&gate);
}
#endif

static bool write_frames(const int16_t *stereo, size_t frames)
{
    size_t written;
    return state != LR_AUDIO_STOPPING &&
           i2s_channel_write(tx, stereo, 4 * frames, &written, 80) == ESP_OK && written == 4 * frames;
}

static bool silence(unsigned blocks)
{
    static const int16_t zeros[2 * DMA_FRAMES];
    while (blocks--) {
        if (!write_frames(zeros, DMA_FRAMES)) return false;
    }
    return true;
}

static bool start_playback(void)
{
    if (i2s_channel_enable(tx) != ESP_OK) return false;
    playing = true;
    previous = 0;
    /* Flush the full DMA ring with SD low, including data from an interrupted turn. */
    if (!silence(DMA_COUNT + 1)) return false;
    portENTER_CRITICAL(&gate);
    /* A cancel during priming must win, including when issued by the sleep path. */
    bool enable = state == LR_AUDIO_EFFECT || state == LR_AUDIO_WAITING;
    if (enable) {
        if (state == LR_AUDIO_WAITING) state = LR_AUDIO_SPEAKING;
        enable = gpio_set_level(PIN_SPK_SD, 1) == ESP_OK;
    }
    portEXIT_CRITICAL(&gate);
    return enable && silence(3); /* amplifier turn-on time */
}

bool speaker_stream(const int16_t *mono, size_t samples)
{
    if (!playing && !start_playback()) return false;
    int16_t stereo[DMA_FRAMES * 2];
    while (samples) {
        size_t count = samples > DMA_FRAMES / 2 ? DMA_FRAMES / 2 : samples;
        lr_speaker_frames(&previous, mono, count, stereo);
        if (!write_frames(stereo, 2 * count)) return false;
        samples -= count;
        mono += count;
    }
    return true;
}

static void task(void *arg)
{
    for (;;) {
        uint32_t command;
        xTaskNotifyWait(0, UINT32_MAX, &command, portMAX_DELAY);
        bool ok = false;
        if (state != LR_AUDIO_STOPPING) {
            if (command == LR_AUDIO_MODE) {
                ok = speaker_stream(mode_start, mode_end - mode_start);
            } else if (command == LR_AUDIO_LEVEL) {
                ok = speaker_stream(level_start, level_end - level_start);
            }
#ifdef CONFIG_LR_VOICE
            else if (command == LR_AUDIO_SEND && recorded >= LR_TALK_MIN_BYTES) {
                ok = voice_exchange(recording, recorded);
            }
#endif
        }
        if (playing) {
            if (ok) ok = silence(DMA_COUNT + 1);
            gpio_set_level(PIN_SPK_SD, 0);
            i2s_channel_disable(tx);
            playing = false;
        }
#ifdef CONFIG_LR_VOICE
        if (command == LR_AUDIO_SEND || command == LR_AUDIO_CANCEL) memset(recording, 0, sizeof(recording));
#endif
        portENTER_CRITICAL(&gate);
        bool failed = !ok && state != LR_AUDIO_STOPPING;
        state = failed ? LR_AUDIO_FAILED : LR_AUDIO_IDLE;
        portEXIT_CRITICAL(&gate);
        if (failed) {
            ESP_LOGW(TAG, "audio unavailable or recording too short");
            vTaskDelay(pdMS_TO_TICKS(800));
            portENTER_CRITICAL(&gate);
            state = LR_AUDIO_IDLE;
            portEXIT_CRITICAL(&gate);
        }
    }
}

void speaker_command(lr_audio_action action)
{
    if (!worker || action == LR_AUDIO_NONE) return;
    bool notify = false;
    portENTER_CRITICAL(&gate);
    if (action == LR_AUDIO_CANCEL) {
        gpio_set_level(PIN_SPK_SD, 0);
        if (state != LR_AUDIO_IDLE) {
            notify = state == LR_AUDIO_RECORDING; /* worker must erase partial recording */
            state = LR_AUDIO_STOPPING;
        }
    } else if (state == LR_AUDIO_IDLE && (action == LR_AUDIO_MODE || action == LR_AUDIO_LEVEL)) {
        state = LR_AUDIO_EFFECT;
        notify = true;
    }
#ifdef CONFIG_LR_VOICE
    else if (state == LR_AUDIO_IDLE && action == LR_AUDIO_RECORD) {
        recorded = 0;
        discard = 7;
        state = LR_AUDIO_RECORDING;
    } else if (state == LR_AUDIO_RECORDING && action == LR_AUDIO_SEND) {
        state = LR_AUDIO_WAITING;
        notify = true;
    }
#endif
    portEXIT_CRITICAL(&gate);
    if (notify) xTaskNotify(worker, action, eSetValueWithOverwrite);
}

void speaker_sleep(void)
{
    speaker_command(LR_AUDIO_CANCEL);
#ifdef CONFIG_LR_VOICE
    voice_disconnect();
#endif
    gpio_set_level(PIN_SPK_SD, 0);
}

esp_err_t speaker_init(void)
{
    i2s_chan_config_t chan = I2S_CHANNEL_DEFAULT_CONFIG(I2S_NUM_1, I2S_ROLE_MASTER);
    chan.dma_desc_num = DMA_COUNT;
    chan.dma_frame_num = DMA_FRAMES;
    chan.auto_clear_after_cb = true;
    ESP_RETURN_ON_ERROR(i2s_new_channel(&chan, &tx, NULL), TAG, "TX");
    i2s_std_config_t cfg = {
        .clk_cfg = I2S_STD_CLK_DEFAULT_CONFIG(LR_SPEAKER_RATE),
        .slot_cfg = I2S_STD_PHILIPS_SLOT_DEFAULT_CONFIG(I2S_DATA_BIT_WIDTH_16BIT, I2S_SLOT_MODE_STEREO),
        .gpio_cfg = {
            .mclk = I2S_GPIO_UNUSED, .bclk = PIN_SPK_BCLK, .ws = PIN_SPK_WS,
            .dout = PIN_SPK_DOUT, .din = I2S_GPIO_UNUSED,
        },
    };
    ESP_RETURN_ON_ERROR(i2s_channel_init_std_mode(tx, &cfg), TAG, "I2S1");
#ifdef CONFIG_LR_VOICE
    const unsigned stack = 10240;
#else
    const unsigned stack = 4096;
#endif
    return xTaskCreate(task, "speaker", stack, NULL, 4, &worker) == pdPASS ? ESP_OK : ESP_ERR_NO_MEM;
}
