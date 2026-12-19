#include "app_controller.h"
#include "sdkconfig.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "freertos/queue.h"
#include "esp_app_desc.h"
#include "esp_timer.h"
#include "nvs_flash.h"
#include <stdio.h>
#include <inttypes.h>
#include <stdatomic.h>

enum { STOP_BIT = 1, RESET_BIT = 2, LOST_BIT = 4, SYNC_BIT = 8 };
typedef struct {
    local_command command;
    uint32_t id, stop_generation;
} request;
typedef struct {
    uint32_t operation;
    int error;
} completion;
static TaskHandle_t owner;
static QueueHandle_t commands, completions;
static atomic_uint flags, stop_generation;
static atomic_int reset_reason;
static uint32_t millis(void) { return (uint32_t)(esp_timer_get_time() / 1000); }
static bool interrupted(void) {
    return (atomic_load(&flags) & (STOP_BIT | RESET_BIT | LOST_BIT)) != 0;
}
static void signal_event(unsigned bits) {
    atomic_fetch_or(&flags, bits);
    xTaskNotifyGive(owner);
}

static void notify(ble_notice type, uint32_t op, int error) {
    if (type == HOST_RESET) {
        atomic_store(&reset_reason, error);
        signal_event(RESET_BIT);
    } else if (type == HOST_SYNC)
        signal_event(SYNC_BIT);
    else {
        completion result = {op, error};
        signal_event(xQueueSend(completions, &result, 0) == pdPASS ? 0 : LOST_BIT);
    }
}
static void post_stop(void) {
    atomic_fetch_add(&stop_generation, 1);
    signal_event(STOP_BIT);
}

#ifdef CONFIG_DFM_CONSOLE
static void console(void *unused) {
    uint32_t id = 0;
    char line[24];
    size_t used = 0;
    bool invalid = false;
    for (;;) {
        int c = getchar();
        if (c == EOF) {
            clearerr(stdin);
            vTaskDelay(1);
            continue;
        }
        if (c != '\r' && c != '\n') {
            if (!c || used >= sizeof line - 1)
                invalid = true;
            else
                line[used++] = (char)c;
            continue;
        }
        if (!used && !invalid)
            continue;
        line[used] = 0;
        request req = {invalid ? CMD_INVALID : parse_command(line), ++id,
                       atomic_load(&stop_generation)};
        used = 0;
        invalid = false;
        if (req.command == CMD_STOP)
            post_stop();
        if (xQueueSend(commands, &req, portMAX_DELAY) == pdPASS)
            xTaskNotifyGive(owner);
    }
}
static void respond(request req, int rc) {
    app_state s = snapshot();
    static const char *const names[] = {"BOOT",      "VALIDATING", "UNCONFIGURED", "IDLE",
                                        "WAIT_SYNC", "READY",      "STARTING",     "ACTIVE",
                                        "STOPPING",  "ERROR"};
    printf("id=%" PRIu32 " ok=%d state=%s error=%d", req.id, rc == 0, names[s.state], rc);
    if (req.command == CMD_STATUS)
        printf(" requested=%d active=%d stopped=%d apple=%d google=%d stage=%d last=%d version=%s",
               s.requested_mode, s.active_mode, s.stop_latched, s.apple, s.google, s.last_stage,
               s.error, esp_app_get_description()->version);
    puts("");
}
#endif

static void run(void) {
    bool held = false;
    int stop_result = 0;
    for (;;) {
        bool down = button_down();
        if (down && !held)
            post_stop();
        held = down;
        unsigned pending = atomic_exchange(&flags, 0);
        if (pending & STOP_BIT) {
            stop_result = controller_request(CMD_STOP);
#ifndef CONFIG_DFM_CONSOLE
            if (stop_result)
                printf("stop failed stage=%d error=%d\n", snapshot().last_stage, stop_result);
#endif
        }
        if (pending & RESET_BIT)
            controller_notice(HOST_RESET, 0, atomic_load(&reset_reason));
        if (pending & LOST_BIT)
            controller_fault(QUEUE, -1);
        completion result;
        while (xQueueReceive(completions, &result, 0) == pdPASS)
            controller_notice(ADV_COMPLETE, result.operation, result.error);
        if (pending & SYNC_BIT)
            controller_notice(HOST_SYNC, 0, 0);
        if (interrupted())
            continue;
#ifdef CONFIG_DFM_CONSOLE
        request req;
        if (xQueuePeek(commands, &req, 0) == pdPASS) {
            if (interrupted())
                continue;
            xQueueReceive(commands, &req, 0);
            int rc;
            if (req.command == CMD_STOP)
                rc = stop_result;
            else if (req.command == CMD_RESUME &&
                     req.stop_generation != atomic_load(&stop_generation))
                rc = -5;
            else
                rc = controller_request(req.command);
            respond(req, rc);
        }
#endif
        if (!interrupted())
            controller_tick();
        if (uxQueueMessagesWaiting(commands))
            continue;
        uint32_t wait = controller_wait();
#if CONFIG_DFM_STOP_GPIO >= 0
        if (wait > 20)
            wait = 20;
#endif
        TickType_t ticks = wait == UINT32_MAX ? portMAX_DELAY : pdMS_TO_TICKS(wait);
        ulTaskNotifyTake(pdTRUE, ticks ? ticks : 1);
    }
}
void app_main(void) {
    int rc = nvs_flash_init();
    if (!rc)
        rc = device_init();
    if (rc) {
        printf("init error=%d\n", rc);
        return;
    }
    owner = xTaskGetCurrentTaskHandle();
    commands = xQueueCreate(8, sizeof(request));
    completions = xQueueCreate(8, sizeof(completion));
    if (!commands || !completions) {
        rc = ESP_ERR_NO_MEM;
        goto cleanup;
    }
    settings cfg = {
        .dwell_ms = CONFIG_DFM_DWELL_MS,
        .millis = millis,
        .interrupted = interrupted,
#ifdef CONFIG_DFM_APPLE
        .apple = true,
#endif
#ifdef CONFIG_DFM_GOOGLE
        .google = true,
#endif
#ifdef CONFIG_DFM_LAB_STATIC
        .lab_static = true,
#endif
    };
#if !defined(CONFIG_DFM_CONSOLE) && CONFIG_DFM_STOP_GPIO < 0
    // No reachable local stop path. Keep this profile diagnostic-only.
    cfg.apple = cfg.google = false;
#endif
    controller_init(cfg);
    rc = radio_init(notify);
    if (rc)
        goto cleanup;
#ifdef CONFIG_DFM_CONSOLE
    if (xTaskCreate(console, "dfm_console", 4096, NULL, 2, NULL) != pdPASS) {
        rc = radio_deinit();
        if (rc) {
            printf("host shutdown error=%d\n", rc);
            vTaskSuspend(NULL);
        }
        rc = ESP_ERR_NO_MEM;
        goto cleanup;
    }
#endif
    run();
cleanup:
    if (commands)
        vQueueDelete(commands);
    if (completions)
        vQueueDelete(completions);
    printf("controller init error=%d\n", rc);
}
