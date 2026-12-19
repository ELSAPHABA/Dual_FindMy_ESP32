#pragma once
#include "storage.h"

typedef enum {
    BOOT,
    VALIDATING,
    UNCONFIGURED,
    IDLE,
    WAIT_SYNC,
    READY,
    STARTING,
    ACTIVE,
    STOPPING,
    ERROR_STATE
} phase;
typedef enum {
    NO_STAGE,
    STORAGE,
    PERSIST,
    POLICY,
    HOST,
    CONFIGURE,
    START,
    STOP,
    TIMER,
    GAP,
    QUEUE
} stage;
typedef enum {
    CHECKED,
    SYNCED,
    RESET_HOST,
    ADVANCE,
    CONFIGURED,
    STARTED,
    EXPIRED,
    STOPPED,
    USER_STOP,
    FAILED
} event_type;
typedef enum { NO_ACTION, CONTINUE, APPLY, BEGIN_ADV, HALT, VERIFY_INACTIVE } action;
typedef struct {
    phase state;
    mode_t_df requested_mode, active_mode;
    bool synced, stop_latched, dual;
    uint32_t epoch, operation_id, timer_generation, stale;
    record_status apple, google;
    stage last_stage;
    int error;
} app_state;
typedef struct {
    event_type type;
    uint32_t epoch, operation_id, timer_generation;
    stage where;
    int error;
} app_event;
typedef struct {
    app_state next;
    action command;
} transition;
transition fsm_step(app_state s, app_event event);
app_event event_for(const app_state *s, event_type type);
bool deadline_due(uint32_t now, uint32_t deadline);
