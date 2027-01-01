#include "ble_manager.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/semphr.h"
#include "nimble/nimble_port.h"
#include "host/ble_hs.h"
#include "services/gap/ble_svc_gap.h"
#include "esp_err.h"
#include <string.h>

static notice_fn notify;
static SemaphoreHandle_t done;
static void sync_cb(void) { notify(HOST_SYNC, 0, 0); }
static void reset_cb(int reason) { notify(HOST_RESET, 0, reason); }
static int gap_cb(struct ble_gap_event *event, void *ctx) {
    if (event->type == BLE_GAP_EVENT_ADV_COMPLETE)
        notify(ADV_COMPLETE, (uintptr_t)ctx, event->adv_complete.reason);
    return 0;
}
static void host_task(void *unused) {
    nimble_port_run();
    xSemaphoreGive(done);
    vTaskDelete(NULL);
}
int radio_init(notice_fn callback) {
    if (!callback || done)
        return ESP_ERR_INVALID_STATE;
    done = xSemaphoreCreateBinary();
    if (!done)
        return ESP_ERR_NO_MEM;
    int rc = nimble_port_init();
    if (!rc) {
        notify = callback;
        ble_hs_cfg.sync_cb = sync_cb;
        ble_hs_cfg.reset_cb = reset_cb;
        ble_svc_gap_init();
        if (xTaskCreatePinnedToCore(host_task, "nimble", CONFIG_BT_NIMBLE_HOST_TASK_STACK_SIZE,
                                    NULL, configMAX_PRIORITIES - 4, NULL,
                                    CONFIG_BT_NIMBLE_PINNED_TO_CORE) == pdPASS)
            return 0;
        nimble_port_deinit();
        rc = ESP_ERR_NO_MEM;
    }
    vSemaphoreDelete(done);
    done = NULL;
    return rc;
}
bool radio_synced(void) { return done && ble_hs_synced(); }
bool radio_active(void) { return done && ble_gap_adv_active(); }
int radio_stop(void) {
    if (!radio_active())
        return 0;
    int rc = ble_gap_adv_stop();
    if (rc && rc != BLE_HS_EALREADY)
        return rc;
    return radio_active() ? ESP_ERR_INVALID_STATE : 0;
}
int radio_configure(const advertisement *ad) {
    if (!radio_synced() || radio_active() || ad->length != 31)
        return ESP_ERR_INVALID_STATE;
    uint8_t actual[6];
    if (ad->mode == APPLE && ad->policy == STATIC_ADDRESS) {
        int rc = ble_hs_id_set_rnd(ad->address);
        if (rc)
            return rc;
        rc = ble_hs_id_copy_addr(BLE_ADDR_RANDOM, actual, NULL);
        if (rc)
            return rc;
        if (memcmp(actual, ad->address, 6))
            return ESP_ERR_INVALID_STATE;
    } else if (ad->mode == GOOGLE && ad->policy == PUBLIC_ADDRESS) {
        int rc = ble_hs_id_copy_addr(BLE_ADDR_PUBLIC, actual, NULL);
        if (rc)
            return rc;
    } else
        return ESP_ERR_NOT_SUPPORTED;
    return ble_gap_adv_set_data(ad->data, ad->length);
}
int radio_start(const advertisement *ad, uint32_t operation) {
    if (!radio_synced() || radio_active())
        return ESP_ERR_INVALID_STATE;
    // 0x80 x 0.625 ms = 80 ms, independent of the mode dwell time.
    struct ble_gap_adv_params p = {.conn_mode = BLE_GAP_CONN_MODE_NON,
                                   .disc_mode = BLE_GAP_DISC_MODE_GEN,
                                   .itvl_min = 0x80,
                                   .itvl_max = 0x80};
    int rc =
        ble_gap_adv_start(ad->policy == STATIC_ADDRESS ? BLE_OWN_ADDR_RANDOM : BLE_OWN_ADDR_PUBLIC,
                          NULL, BLE_HS_FOREVER, &p, gap_cb, (void *)(uintptr_t)operation);
    if (rc)
        return rc;
    return radio_active() ? 0 : ESP_ERR_INVALID_STATE;
}
int radio_deinit(void) {
    if (!done)
        return 0;
    int rc = radio_stop();
    if (rc)
        return rc;
    rc = nimble_port_stop();
    if (rc)
        return rc;
    if (!xSemaphoreTake(done, pdMS_TO_TICKS(5000)))
        return ESP_ERR_TIMEOUT;
    rc = nimble_port_deinit();
    vSemaphoreDelete(done);
    done = NULL;
    return rc;
}
