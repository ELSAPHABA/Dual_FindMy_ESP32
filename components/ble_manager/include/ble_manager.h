#pragma once
#include "protocol.h"
typedef enum { HOST_SYNC, HOST_RESET, ADV_COMPLETE } ble_notice;
typedef void (*notice_fn)(ble_notice event, uint32_t operation, int error);
int radio_init(notice_fn notify);
int radio_deinit(void);
int radio_stop(void);
int radio_configure(const advertisement *ad);
int radio_start(const advertisement *ad, uint32_t operation);
bool radio_active(void);
bool radio_synced(void);
