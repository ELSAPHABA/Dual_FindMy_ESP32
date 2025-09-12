// Dual_FindMy_ESP32.c (improved with macless-haystack style key handling)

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

// Partition labels (match partitions_dual.csv)
#define PART_LABEL_APPLE  "key_apple"   // 28B (OpenHaystack public key)
#define PART_LABEL_GOOGLE "key_google"  // 20B (Google FMDN EID)

// Key sizes
#define APPLE_KEY_LEN  28
#define GOOGLE_KEY_LEN 20

#define ADV_LEN 31
#define ADV_SWITCH_MS 1500   // Switch interval between Apple/Google
#define ADV_ITVL      0x80   // 50ms adv interval

static uint8_t g_apple_key[APPLE_KEY_LEN];
static uint8_t g_google_key[GOOGLE_KEY_LEN];
static bool    g_have_apple = false;
static bool    g_have_google = false;

static uint8_t adv_apple[ADV_LEN];
static uint8_t adv_google[ADV_LEN];

static TimerHandle_t adv_timer = NULL;
static int current_mode = 0; // 1=Apple, 2=Google

// ===== Partition helper =====
static esp_err_t read_partition_label(const char *label, void *dst, size_t size)
{
    const esp_partition_t *p = esp_partition_find_first(ESP_PARTITION_TYPE_DATA,
                                                        ESP_PARTITION_SUBTYPE_ANY,
                                                        label);
    if (!p) {
        ESP_LOGW(LOG_TAG, "Partition '%s' not found", label);
        return ESP_ERR_NOT_FOUND;
    }
    return esp_partition_read(p, 0, dst, size);
}

// ===== Build payloads (OpenHaystack + Google) =====
static void build_apple_payload(uint8_t out[ADV_LEN], const uint8_t *public_key)
{
    memset(out, 0, ADV_LEN);
    out[0] = 0x1e; out[1] = 0xff; out[2] = 0x4c; out[3] = 0x00;
    out[4] = 0x12; out[5] = 0x19; out[6] = 0x00;
    memcpy(&out[7], &public_key[6], 22);
    out[29] = public_key[0] >> 6;
    out[30] = 0x00;
}

static void build_google_payload(uint8_t out[ADV_LEN], const uint8_t *eid20)
{
    memset(out, 0, ADV_LEN);
    out[0]=0x02; out[1]=0x01; out[2]=0x06;
    out[3]=0x19; out[4]=0x16; out[5]=0xAA; out[6]=0xFE; out[7]=0x41;
    memcpy(&out[8], eid20, 20);
    out[28] = 0x00;
}

// ===== Advertising control =====
static void adv_common_params(struct ble_gap_adv_params *p)
{
    memset(p, 0, sizeof(*p));
    p->conn_mode = BLE_GAP_CONN_MODE_NON;
    p->disc_mode = BLE_GAP_DISC_MODE_GEN;
    p->itvl_min  = ADV_ITVL;
    p->itvl_max  = ADV_ITVL;
}

static int gap_event_cb(struct ble_gap_event *event, void *arg)
{
    return 0;
}

static void start_adv_with_payload(const uint8_t *payload, size_t len)
{
    struct ble_gap_adv_params params; adv_common_params(&params);
    ble_gap_adv_stop();
    ble_gap_adv_set_data(payload, (int)len);
    ble_gap_adv_start(BLE_OWN_ADDR_PUBLIC, NULL, BLE_HS_FOREVER, &params, gap_event_cb, NULL);
}

static void start_adv_apple(void)
{
    if (!g_have_apple) return;
    current_mode = 1;
    start_adv_with_payload(adv_apple, sizeof(adv_apple));
    ESP_LOGI(LOG_TAG, "Advertising Apple key");
}

static void start_adv_google(void)
{
    if (!g_have_google) return;
    current_mode = 2;
    start_adv_with_payload(adv_google, sizeof(adv_google));
    ESP_LOGI(LOG_TAG, "Advertising Google key");
}

static void adv_timer_cb(TimerHandle_t xTimer)
{
    if (g_have_apple && g_have_google) {
        if (current_mode == 1) start_adv_google();
        else start_adv_apple();
    }
}

// ===== BLE host task =====
static void ble_host_task(void *param)
{
    nimble_port_run();
    nimble_port_freertos_deinit();
}

static void on_sync(void)
{
    ble_svc_gap_device_name_set("ESP32-DualFindMy");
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
        ESP_LOGW(LOG_TAG, "No keys found");
    }
}

void app_main(void)
{
    ESP_ERROR_CHECK(nvs_flash_init());

    // Load keys from partitions (new macless-style)
    if (read_partition_label(PART_LABEL_APPLE, g_apple_key, APPLE_KEY_LEN) == ESP_OK) {
        g_have_apple = true;
        build_apple_payload(adv_apple, g_apple_key);
    }
    if (read_partition_label(PART_LABEL_GOOGLE, g_google_key, GOOGLE_KEY_LEN) == ESP_OK) {
        g_have_google = true;
        build_google_payload(adv_google, g_google_key);
    }

    ESP_ERROR_CHECK(nimble_port_init());
    ble_svc_gap_init();
    ble_hs_cfg.sync_cb = on_sync;
    nimble_port_freertos_init(ble_host_task);
}