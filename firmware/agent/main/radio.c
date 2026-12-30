/* Single-owner NimBLE peripheral. All GAP/GATT state lives on the host queue.
 * The board loop exchanges a snapshot, a permission gate and bounded events. */
#include "radio.h"

#include <string.h>
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "host/ble_hs.h"
#include "host/ble_store.h"
#include "host/util/util.h"
#include "nimble/nimble_port.h"
#include "nimble/nimble_port_freertos.h"
#include "nvs.h"
#include "services/gap/ble_svc_gap.h"
#include "services/gatt/ble_svc_gatt.h"

#if !CONFIG_BT_NIMBLE_NVS_PERSIST || !CONFIG_BT_NIMBLE_SM_SC_ONLY || \
    CONFIG_BT_NIMBLE_MAX_BONDS != 1 || CONFIG_BT_NIMBLE_MAX_CONNECTIONS != 1 || \
    defined(CONFIG_BT_NIMBLE_HANDLE_REPEAT_PAIRING_DELETION) || defined(CONFIG_BT_NIMBLE_SM_SC_DEBUG_KEYS)
#error "Agent requires one persistent LE Secure Connections bond and physical unlink"
#endif

void ble_store_config_init(void);

/* 70F0A10x-75B1-4DF8-9F75-3011647EAD01 in BLE little-endian byte order. */
#define LR_UUID(n) BLE_UUID128_INIT(0x01,0xad,0x7e,0x64,0x11,0x30,0x75,0x9f, \
                                    0xf8,0x4d,0xb1,0x75,n,0xa1,0xf0,0x70)
static const ble_uuid128_t service_uuid = LR_UUID(0x00);
static const ble_uuid128_t state_uuid = LR_UUID(0x01);
static const ble_uuid128_t event_uuid = LR_UUID(0x02);
static const char *TAG = "agent-ble";

typedef struct {
    lr_agent_command cmd;
    uint32_t created;
} radio_item;

static portMUX_TYPE mux = portMUX_INITIALIZER_UNLOCKED;
static lr_agent_peer published;
static bool enabled, stop_requested, stopped = true;
static TaskHandle_t supervisor;
static QueueHandle_t pending;

/* Host task only, except while it is stopped. */
static struct {
    lr_agent_peer peer;
    ble_addr_t owner;
    uint8_t addr_type;
    uint16_t conn;
    uint32_t pair_time, connect_time;
    bool subscribed, trusted;
} host;
static uint16_t event_handle;
static struct ble_npl_event poll_event;

static uint32_t clock_ms(void)
{
    return (uint32_t)(esp_timer_get_time() / 1000);
}

static bool permitted(void)
{
    portENTER_CRITICAL(&mux);
    bool ok = enabled && !stop_requested;
    portEXIT_CRITICAL(&mux);
    return ok;
}

lr_agent_peer radio_snapshot(void)
{
    portENTER_CRITICAL(&mux);
    lr_agent_peer copy = published;
    portEXIT_CRITICAL(&mux);
    return copy;
}

static void publish(void)
{
    portENTER_CRITICAL(&mux);
    if (enabled && !stop_requested) published = host.peer;
    portEXIT_CRITICAL(&mux);
}

static bool read_owner(void)
{
    int count = 0;
    if (ble_store_util_bonded_peers(&host.owner, &count, 1) != 0) return false;
    host.peer.paired = count == 1;
    return true;
}

static bool window(void)
{
    return host.peer.pairing && clock_ms() - host.pair_time < LR_PAIR_MS;
}

static void close_link(void)
{
    host.trusted = host.subscribed = false;
    host.peer.stream = (lr_agent_stream){0};
    publish();
    if (host.conn != BLE_HS_CONN_HANDLE_NONE) {
        ble_gap_terminate(host.conn, BLE_ERR_REM_USER_CONN_TERM);
    }
}

static bool secure(uint16_t conn)
{
    struct ble_gap_conn_desc d;
    return permitted() && host.peer.ready && host.peer.paired && conn == host.conn &&
           ble_gap_conn_find(conn, &d) == 0 && d.sec_state.encrypted &&
           d.sec_state.bonded && d.sec_state.key_size == 16 &&
           ble_addr_cmp(&host.owner, &d.peer_id_addr) == 0;
}

static int access_state(uint16_t conn, uint16_t attr, struct ble_gatt_access_ctxt *ctxt, void *arg)
{
    (void)attr;
    (void)arg;
    if (ctxt->op != BLE_GATT_ACCESS_OP_WRITE_CHR) return BLE_ATT_ERR_WRITE_NOT_PERMITTED;
    if (!host.trusted || !secure(conn)) return BLE_ATT_ERR_INSUFFICIENT_ENC;
    /* The Mac subscribes first. A one-way status writer cannot arm PTT. */
    if (!host.subscribed) return BLE_ATT_ERR_INSUFFICIENT_AUTHOR;
    uint8_t b[LR_AGENT_LEN];
    if (OS_MBUF_PKTLEN(ctxt->om) != sizeof(b) ||
        ble_hs_mbuf_to_flat(ctxt->om, b, sizeof(b), NULL)) {
        return BLE_ATT_ERR_INVALID_ATTR_VALUE_LEN;
    }
    uint32_t now = clock_ms();
    if (host.peer.stream.seen && !lr_agent_fresh(&host.peer.stream, now)) {
        /* A late packet must not revive a timed-out recording in the gap
         * between host polls. A new connection must start a new stream. */
        return BLE_ATT_ERR_UNLIKELY;
    }
    if (!lr_agent_receive(&host.peer.stream, b, sizeof(b), now)) return BLE_ATT_ERR_UNLIKELY;
    publish();
    return 0;
}

static const struct ble_gatt_svc_def services[] = {
    {
        .type = BLE_GATT_SVC_TYPE_PRIMARY,
        .uuid = &service_uuid.u,
        .characteristics = (struct ble_gatt_chr_def[]){
            {
                .uuid = &state_uuid.u,
                .access_cb = access_state,
                .flags = BLE_GATT_CHR_F_WRITE | BLE_GATT_CHR_F_WRITE_ENC,
                .min_key_size = 16,
            },
            {
                .uuid = &event_uuid.u,
                .access_cb = access_state,
                .flags = BLE_GATT_CHR_F_NOTIFY | BLE_GATT_CHR_F_NOTIFY_INDICATE_ENC,
                .min_key_size = 16,
                .val_handle = &event_handle,
            },
            {0}
        }
    },
    {0}
};

static int gap_event(struct ble_gap_event *e, void *arg)
{
    (void)arg;
    switch (e->type) {
    case BLE_GAP_EVENT_CONNECT:
        if (e->connect.status) break;
        host.conn = e->connect.conn_handle;
        host.connect_time = clock_ms();
        ++host.peer.generation;
        if (!permitted() || (!host.peer.paired && !window())) {
            close_link();
        } else {
            /* The central may already have started encryption on reconnect.
             * EALREADY is not a grant; wait for ENC_CHANGE in either case. */
            int rc = ble_gap_security_initiate(host.conn);
            if (rc && rc != BLE_HS_EALREADY) close_link();
        }
        break;
    case BLE_GAP_EVENT_ENC_CHANGE:
        if (e->enc_change.conn_handle != host.conn) break;
        if (e->enc_change.status || !permitted()) {
            close_link();
            break;
        }
        if (!host.peer.paired) {
            /* IDF 6.1.1 ble_sm_process_result persists the peer identity and
             * keys before ENC_CHANGE, but after PAIRING_COMPLETE. */
            bool timely = window();
            host.peer.pairing = false;
            if (!read_owner()) host.peer.ready = false;
            if (!timely && host.peer.paired) {
                /* Completion outside the physical pairing window is invalid. */
                if (ble_gap_unpair(&host.owner) || !read_owner()) host.peer.ready = false;
            }
        }
        host.trusted = secure(host.conn);
        if (!host.trusted) close_link();
        break;
    case BLE_GAP_EVENT_REPEAT_PAIRING:
        /* Never replace an existing bond on a remote request. */
        return BLE_GAP_REPEAT_PAIRING_IGNORE;
    case BLE_GAP_EVENT_SUBSCRIBE:
        if (e->subscribe.conn_handle == host.conn && e->subscribe.attr_handle == event_handle) {
            host.subscribed = e->subscribe.cur_notify;
            if (!host.subscribed && host.trusted) close_link();
        }
        break;
    case BLE_GAP_EVENT_NOTIFY_TX:
        if (e->notify_tx.conn_handle == host.conn && e->notify_tx.attr_handle == event_handle &&
            e->notify_tx.status != 0) close_link();
        break;
    case BLE_GAP_EVENT_DISCONNECT:
        host.conn = BLE_HS_CONN_HANDLE_NONE;
        host.trusted = host.subscribed = false;
        host.peer.stream = (lr_agent_stream){0};
        break;
    default:
        break;
    }
    publish();
    return 0;
}

static void advertise(void)
{
    struct ble_hs_adv_fields adv = {
        .flags = BLE_HS_ADV_F_DISC_GEN | BLE_HS_ADV_F_BREDR_UNSUP,
        .uuids128 = &service_uuid, .num_uuids128 = 1, .uuids128_is_complete = 1,
    };
    const char *name = ble_svc_gap_device_name();
    struct ble_hs_adv_fields scan = {
        .name = (const uint8_t *)name, .name_len = strlen(name), .name_is_complete = 1,
    };
    /* Fast only in the explicit enrollment window. Reconnect advertisement
     * interval 0.5 s in 0.625 ms units. */
    struct ble_gap_adv_params params = {
        .conn_mode = BLE_GAP_CONN_MODE_UND, .disc_mode = BLE_GAP_DISC_MODE_GEN,
        .itvl_min = window() ? 160 : 800, .itvl_max = window() ? 176 : 832,
    };
    if (!ble_gap_adv_set_fields(&adv) && !ble_gap_adv_rsp_set_fields(&scan)) {
        ble_gap_adv_start(host.addr_type, NULL, BLE_HS_FOREVER, &params, gap_event, NULL);
    }
}

static void handle_command(const radio_item *item)
{
    const lr_agent_command *cmd = &item->cmd;
    if (clock_ms() - item->created > 250) {
        if (cmd->notify) close_link();
        return;
    }
    if (cmd->forget && host.peer.paired) {
        host.peer.pairing = false;
        close_link();
        if (ble_gap_adv_active()) ble_gap_adv_stop();
        if (ble_gap_unpair(&host.owner) || !read_owner()) host.peer.ready = false;
    } else if (cmd->pair && !host.peer.paired) {
        host.pair_time = item->created;
        host.peer.pairing = true;
    } else if (cmd->notify && host.trusted && cmd->generation == host.peer.generation &&
               lr_agent_fresh(&host.peer.stream, clock_ms())) {
        if (!host.subscribed || !secure(host.conn)) {
            close_link();
            return;
        }
        struct os_mbuf *om = ble_hs_mbuf_from_flat(cmd->bytes, LR_AGENT_LEN);
        /* The API consumes om even on error. Disconnect to cancel on the Mac
         * if a release or a cancellation cannot be delivered. */
        if (!om || ble_gatts_notify_custom(host.conn, event_handle, om)) close_link();
    }
}

static void poll_host(struct ble_npl_event *ev)
{
    (void)ev;
    if (!permitted() || !host.peer.ready) return;
    radio_item item;
    while (xQueueReceive(pending, &item, 0) == pdTRUE) handle_command(&item);
    if (!window()) host.peer.pairing = false;
    if (!(host.peer.paired || host.peer.pairing)) {
        if (ble_gap_adv_active()) ble_gap_adv_stop();
        if (host.conn != BLE_HS_CONN_HANDLE_NONE) close_link();
    } else if (host.conn == BLE_HS_CONN_HANDLE_NONE) {
        if (!ble_gap_adv_active()) advertise();
    } else if (host.peer.stream.seen ? !lr_agent_fresh(&host.peer.stream, clock_ms())
                                     : clock_ms() - host.connect_time > 30000) {
        close_link();
    }
    publish();
}

static void reset_host(int reason)
{
    (void)reason;
    host.conn = BLE_HS_CONN_HANDLE_NONE;
    host.peer.ready = host.peer.pairing = host.trusted = host.subscribed = false;
    host.peer.stream = (lr_agent_stream){0};
    publish();
}

static void sync_host(void)
{
    host.peer.ready = !ble_hs_util_ensure_addr(0) &&
                      !ble_hs_id_infer_auto(0, &host.addr_type) && read_owner();
    publish();
}

static void run_host(void *unused)
{
    (void)unused;
    nimble_port_run();
    nimble_port_freertos_deinit();
}

static bool start_host(void)
{
    nvs_stats_t stats;
    /* Do not erase or recover full/invalid NVS. It contains power guards. */
    if (nvs_get_stats(NULL, &stats) != ESP_OK || nimble_port_init() != ESP_OK) return false;
    reset_host(0);
    ble_hs_cfg.sync_cb = sync_host;
    ble_hs_cfg.reset_cb = reset_host;
    ble_hs_cfg.sm_io_cap = BLE_HS_IO_NO_INPUT_OUTPUT;
    ble_hs_cfg.sm_bonding = 1;
    ble_hs_cfg.sm_sc = 1;
    ble_hs_cfg.sm_sc_only = 1;
    ble_hs_cfg.sm_our_key_dist = BLE_SM_PAIR_KEY_DIST_ENC | BLE_SM_PAIR_KEY_DIST_ID;
    ble_hs_cfg.sm_their_key_dist = ble_hs_cfg.sm_our_key_dist;
    ble_hs_cfg.store_status_cb = NULL; /* Never automatically evict a bond. */
    ble_store_config_init();
    ble_svc_gap_init();
    ble_svc_gatt_init();
    if (ble_svc_gap_device_name_set("Light Ring") ||
        ble_gatts_count_cfg(services) || ble_gatts_add_svcs(services)) {
        nimble_port_deinit();
        return false;
    }
    ble_npl_event_init(&poll_event, poll_host, NULL);
    nimble_port_freertos_init(run_host);
    return true;
}

static void supervise(void *unused)
{
    (void)unused;
    for (;;) {
        portENTER_CRITICAL(&mux);
        stopped = true;
        stop_requested = false;
        published = (lr_agent_peer){0};
        portEXIT_CRITICAL(&mux);
        while (!permitted()) {
            ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
            portENTER_CRITICAL(&mux);
            stop_requested = false;
            portEXIT_CRITICAL(&mux);
        }
        portENTER_CRITICAL(&mux);
        stopped = false;
        portEXIT_CRITICAL(&mux);
        xQueueReset(pending);
        if (!start_host()) {
            ESP_LOGE(TAG, "BLE init failed, offline until reboot");
            break;
        }
        while (permitted()) {
            if (ble_hs_synced() && !ble_npl_event_is_queued(&poll_event)) {
                ble_npl_eventq_put(nimble_port_get_dflt_eventq(), &poll_event);
            }
            ulTaskNotifyTake(pdTRUE, pdMS_TO_TICKS(25));
        }
        if (nimble_port_stop() != 0) break;
        ble_npl_event_deinit(&poll_event);
        if (nimble_port_deinit() != ESP_OK) break;
    }
    portENTER_CRITICAL(&mux);
    published = (lr_agent_peer){0};
    stopped = true;
    portEXIT_CRITICAL(&mux);
    /* Keep task handle valid even if the stack cannot be initialized. */
    for (;;) ulTaskNotifyTake(pdTRUE, portMAX_DELAY);
}

void radio_submit(const lr_agent_command *cmd)
{
    if (!supervisor && cmd->enable) {
        if (!pending) pending = xQueueCreate(4, sizeof(radio_item));
        if (!pending || xTaskCreatePinnedToCore(supervise, "ble-control", 6144, NULL, 4,
                                               &supervisor, 0) != pdPASS) return;
    }
    if (!supervisor) return;
    bool send = cmd->enable && (cmd->notify || cmd->pair || cmd->forget);
    radio_item item = {.cmd = *cmd, .created = clock_ms()};
    bool overflow = send && xQueueSend(pending, &item, 0) != pdTRUE;
    portENTER_CRITICAL(&mux);
    bool wake = send || enabled != cmd->enable;
    enabled = cmd->enable;
    if (!enabled || overflow) {
        stop_requested = true;
        published = (lr_agent_peer){0};
    }
    portEXIT_CRITICAL(&mux);
    if (wake) xTaskNotifyGive(supervisor);
}

void radio_quiesce(void)
{
    radio_submit(&(lr_agent_command){0});
    /* Cut LEDs and force USB100 before this call. Never defer thermal
     * shutdown indefinitely for a central that will not disconnect. */
    for (int i = 0; i < 50; ++i) {
        portENTER_CRITICAL(&mux);
        bool done = stopped;
        portEXIT_CRITICAL(&mux);
        if (done) return;
        vTaskDelay(pdMS_TO_TICKS(10));
    }
    ESP_LOGW(TAG, "bounded BLE shutdown timed out");
}
