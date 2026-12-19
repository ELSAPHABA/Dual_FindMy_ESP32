#pragma once
#include "app_fsm.h"
#include "device_manager.h"
#include "ble_manager.h"

typedef struct {
    bool apple, google, lab_static;
    uint32_t dwell_ms;
    bool (*interrupted)(void);
    uint32_t (*millis)(void);
} settings;
void controller_init(settings config);
app_state snapshot(void);
int controller_request(local_command command);
void controller_notice(ble_notice type, uint32_t operation, int error);
void controller_fault(stage where, int error);
uint32_t controller_wait(void);
void controller_tick(void);
