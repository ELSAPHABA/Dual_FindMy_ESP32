#include <stdio.h>
#include <stdint.h>
#include <stdbool.h>
#include <string.h>

#include "esp_log.h"
#include "esp_system.h"
#include "nvs_flash.h"
#include "esp_partition.h"

#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/timers.h"

// NimBLE (IDF v5.x)
#include "esp_nimble_hci.h"
#include "nimble/nimble_port.h"
#include "nimble/nimble_port_freertos.h"
#include "host/ble_hs.h"
#include "host/util/util.h"
#include "services/gap/ble_svc_gap.h"

#define LOG_TAG "DUAL_FINDMY"

// ====== Build-time knobs ======
// Switch interval between Apple and Google frames (ms)
#ifndef ADV_SWITCH_MS
#define ADV_SWITCH_MS 1500
#endif

// Advertising interval (0x20 = 20 ms; value * 0.625 ms)
#ifndef ADV_ITVL
#define ADV_ITVL 0x80   // 80 * 0.625ms ~ 50ms
#endif

// Partition labels (match partitions_dual.csv)
#define PART_LABEL_APPLE  "key_apple"   // 28 bytes (OpenHaystack public key, raw from base64)
#define PART_LABEL_GOOGLE "key_google"  // 20 bytes (FMDN EID raw bytes)

// Key sizes
#define APPLE_KEY_LEN  28
#define GOOGLE_KEY_LEN 20

// Advertising payload sizes
#define ADV_LEN 31

static uint8_t g_apple_key[APPLE_KEY_LEN];
static uint8_t g_google_key[GOOGLE_KEY_LEN];
static bool    g_have_apple = false;
static bool    g_have_google = false;

static uint8_t g_addr_rnd[6];
static bool    g_addr_rnd_set = false;

static uint8_t adv_apple[ADV_LEN];
static uint8_t adv_google[ADV_LEN];

static TimerHandle_t adv_timer = NULL;
static int current_mode = 0; // 0=none, 1=Apple, 2=Google

static int gap_event_cb(struct ble_gap_event *event, void *arg);
static void start_adv_apple(void);
static void start_adv_google(void);

// ====== Partition helpers ======
static esp_err_t read_partition_label(const char *label, void *dst, size_t size)
{
    const esp_partition_t *p = esp_partition_find_first(ESP_PARTITION_TYPE_DATA,
                                                        ESP_PARTITION_SUBTYPE_ANY,
                                                        label);
    if (!p) {
        ESP_LOGW(LOG_TAG, "Partition '%s' not found", label);
        return ESP_ERR_NOT_FOUND;
    }
    if (size > p->size) {
        ESP_LOGW(LOG_TAG, "Requested %u bytes > partition size %u for '%s'",
                 (unsigned)size, (unsigned)p->size, label);
        size = p->size;
    }
    return esp_partition_read(p, 0, dst, size);
}

// ====== OpenHaystack helpers (payload + static random addr)
static void set_addr_from_key(uint8_t addr[6], const uint8_t *public_key)
{
    // Copy first 6 bytes, set top two bits of first byte to 1 (static random)
    addr[0] = public_key[0] | 0b11000000;
    addr[1] = public_key[1];
    addr[2] = public_key[2];
    addr[3] = public_key[3];
    addr[4] = public_key[4];
    addr[5] = public_key[5];
}

static void build_apple_payload(uint8_t out[ADV_LEN], const uint8_t *public_key)
{
    // 31B MFG data only, as in OpenHaystack (0x4C00 Apple)
    // [0] len(30), [1] 0xFF, [2..3] company, [4..5] type, [6] state,
    // [7..28] last 22 bytes of key, [29] top 2 bits of key[0], [30] hint
    memset(out, 0, ADV_LEN);
    out[0] = 0x1e;             // length (30)
    out[1] = 0xff;             // type: manufacturer specific
    out[2] = 0x4c; out[3] = 0x00; // Apple company ID
    out[4] = 0x12; out[5] = 0x19; // Offline Finding type & length
    out[6] = 0x00;                // state

    memcpy(&out[7], &public_key[6], 22); // last 22 bytes
    out[29] = public_key[0] >> 6;        // first two bits
    out[30] = 0x00;                      // hint
}

// ====== Google FMDN helpers (payload)
static void build_google_payload(uint8_t out[ADV_LEN], const uint8_t *eid20)
{
    // [0..2] Flags (0x02,0x01,0x06)
    // [3] len(0x19), [4] 0x16 (Service Data), [5..6] UUID 0xFEAA, [7] frame 0x41
    // [8..27] 20-byte EID, [28] hashed flags (0)
    memset(out, 0, ADV_LEN);
    out[0] = 0x02; out[1] = 0x01; out[2] = 0x06;
    out[3] = 0x19; out[4] = 0x16; out[5] = 0xAA; out[6] = 0xFE; out[7] = 0x41;
    memcpy(&out[8], eid20, 20);
    out[28] = 0x00; // hashed flags
}

// ====== Advertising start/stop ======
static void adv_common_params(struct ble_gap_adv_params *p)
{
    memset(p, 0, sizeof(*p));
    p->conn_mode = BLE_GAP_CONN_MODE_NON;  // non-connectable
    p->disc_mode = BLE_GAP_DISC_MODE_GEN;  // general discoverable (ok with raw data)
    p->itvl_min  = ADV_ITVL;
    p->itvl_max  = ADV_ITVL;
}

static int gap_event_cb(struct ble_gap_event *event, void *arg)
{
    switch (event->type) {
        case BLE_GAP_EVENT_ADV_COMPLETE:
            ESP_LOGD(LOG_TAG, "ADV complete, reason=%d", event->adv_complete.reason);
            break;
        default:
            break;
    }
    return 0;
}

static void start_adv_with_payload(const uint8_t *payload, size_t len)
{
    struct ble_gap_adv_params params; adv_common_params(&params);

    // Ensure we use RANDOM address if we set one; otherwise let NimBLE decide
    uint8_t own_addr_type = g_addr_rnd_set ? BLE_OWN_ADDR_RANDOM : BLE_OWN_ADDR_PUBLIC;

    ble_gap_adv_stop();
    ble_gap_adv_set_data(payload, (int)len);
    int rc = ble_gap_adv_start(own_addr_type, NULL, BLE_HS_FOREVER, &params, gap_event_cb, NULL);
    if (rc != 0) {
        ESP_LOGE(LOG_TAG, "ble_gap_adv_start rc=%d", rc);
    }
}

static void start_adv_apple(void)
{
    if (!g_have_apple) return;
    current_mode = 1;
    start_adv_with_payload(adv_apple, sizeof(adv_apple));
    ESP_LOGI(LOG_TAG, "Advertising APPLE (OpenHaystack)");
}

static void start_adv_google(void)
{
    if (!g_have_google) return;
    current_mode = 2;
    start_adv_with_payload(adv_google, sizeof(adv_google));
    ESP_LOGI(LOG_TAG, "Advertising GOOGLE (FMDN)");
}

static void adv_timer_cb(TimerHandle_t xTimer)
{
    if (g_have_apple && g_have_google) {
        if (current_mode == 1) {
            start_adv_google();
        } else {
            start_adv_apple();
        }
    }
}

// ====== BLE host task
static void ble_host_task(void *param)
{
    nimble_port_run();
    nimble_port_freertos_deinit();
}

static void on_sync(void)
{
    // Address selection: prefer Apple-derived static random if Apple key present
    if (g_have_apple) {
        set_addr_from_key(g_addr_rnd, g_apple_key);
        int rc = ble_hs_id_set_rnd(g_addr_rnd);
        if (rc == 0) {
            g_addr_rnd_set = true;
            ESP_LOGI(LOG_TAG, "Set static random addr %02X:%02X:%02X:%02X:%02X:%02X",
                     g_addr_rnd[5], g_addr_rnd[4], g_addr_rnd[3], g_addr_rnd[2], g_addr_rnd[1], g_addr_rnd[0]);
        } else {
            ESP_LOGW(LOG_TAG, "Failed to set rnd addr rc=%d", rc);
        }
    }

    ble_svc_gap_device_name_set("ESP32-DualFindMy");

    // Start advertising based on what keys we have
    if (g_have_apple && g_have_google) {
        start_adv_apple();
        if (!adv_timer) {
            adv_timer = xTimerCreate("adv_cycle", pdMS_TO_TICKS(ADV_SWITCH_MS), pdTRUE, NULL, adv_timer_cb);
            xTimerStart(adv_timer, 0);
        }
    } else if (g_have_apple) {
        start_adv_apple();
    } else if (g_have_google) {
        start_adv_google();
    } else {
        ESP_LOGW(LOG_TAG, "No keys found; not advertising");
    }
}

void app_main(void)
{
    // NVS (required by BLE/NimBLE)
    esp_err_t ret = nvs_flash_init();
    if (ret == ESP_ERR_NVS_NO_FREE_PAGES || ret == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        ESP_ERROR_CHECK(nvs_flash_init());
    }

    // Load keys
    if (read_partition_label(PART_LABEL_APPLE, g_apple_key, APPLE_KEY_LEN) == ESP_OK) {
        g_have_apple = true;
        build_apple_payload(adv_apple, g_apple_key);
        ESP_LOGI(LOG_TAG, "Apple key loaded");
    }
    if (read_partition_label(PART_LABEL_GOOGLE, g_google_key, GOOGLE_KEY_LEN) == ESP_OK) {
        g_have_google = true;
        build_google_payload(adv_google, g_google_key);
        ESP_LOGI(LOG_TAG, "Google key loaded");
    }

    // NimBLE init
    ESP_ERROR_CHECK(nimble_port_init());
    ble_svc_gap_init();
    ble_hs_cfg.sync_cb = on_sync;

    // Host task
    nimble_port_freertos_init(ble_host_task);
}