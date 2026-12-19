#include "app_fsm.h"

app_event event_for(const app_state *s, event_type type) {
    return (app_event){type, s->epoch, s->operation_id, s->timer_generation, NO_STAGE, 0};
}
bool deadline_due(uint32_t now, uint32_t deadline) {
    return (uint32_t)(now - deadline) < 0x80000000u;
}
static transition fail(app_state s, stage where, int err) {
    s.state = ERROR_STATE;
    s.stop_latched = true;
    s.requested_mode = NONE;
    s.last_stage = where;
    s.error = err;
    s.timer_generation++;
    s.operation_id++;
    if (where == STOP)
        s.active_mode = UNKNOWN;
    return (transition){s, VERIFY_INACTIVE};
}

transition fsm_step(app_state s, app_event e) {
    if (e.type == USER_STOP) {
        s.stop_latched = true;
        s.requested_mode = NONE;
        s.operation_id++;
        s.timer_generation++;
        s.state = STOPPING;
        return (transition){s, HALT};
    }
    if (e.type == RESET_HOST) {
        s.epoch++;
        s.operation_id++;
        s.timer_generation++;
        s.synced = false;
        s.requested_mode = NONE;
        s.active_mode = UNKNOWN;
        if (s.state != ERROR_STATE && s.state != UNCONFIGURED)
            s.state = s.stop_latched ? IDLE : WAIT_SYNC;
        return (transition){s, NO_ACTION};
    }
    if (e.epoch != s.epoch || e.operation_id != s.operation_id ||
        (e.type == EXPIRED && e.timer_generation != s.timer_generation)) {
        s.stale++;
        return (transition){s, e.type == STARTED ? VERIFY_INACTIVE : NO_ACTION};
    }
    switch (e.type) {
    case FAILED:
        return fail(s, e.where, e.error);
    case CHECKED:
        if (s.state != VALIDATING)
            break;
        if (s.apple > VALID || s.google > VALID)
            return fail(s, STORAGE, e.error ? e.error : -1);
        s.dual = s.apple == VALID && s.google == VALID;
        s.error = 0;
        s.last_stage = NO_STAGE;
        if (s.apple == EMPTY && s.google == EMPTY) {
            s.state = UNCONFIGURED;
            s.stop_latched = true;
        } else
            s.state = s.stop_latched ? IDLE : (s.synced ? READY : WAIT_SYNC);
        return (transition){s, s.state == READY ? CONTINUE : NO_ACTION};
    case SYNCED:
        if (s.synced)
            break;
        s.synced = true;
        s.active_mode = NONE;
        if (s.state == WAIT_SYNC && !s.stop_latched) {
            s.state = READY;
            return (transition){s, CONTINUE};
        }
        break;
    case ADVANCE:
        if (s.state != READY || s.stop_latched || !s.synced)
            break;
        if (s.requested_mode == NONE)
            s.requested_mode = s.apple == VALID ? APPLE : GOOGLE;
        s.state = STARTING;
        s.operation_id++;
        return (transition){s, APPLY};
    case CONFIGURED:
        if (s.state == STARTING && !s.stop_latched)
            return (transition){s, BEGIN_ADV};
        break;
    case STARTED:
        if (s.state != STARTING || s.stop_latched)
            return (transition){s, VERIFY_INACTIVE};
        s.active_mode = s.requested_mode;
        s.state = ACTIVE;
        if (s.dual)
            s.timer_generation++;
        break;
    case EXPIRED:
        if (s.state != ACTIVE || !s.dual || s.stop_latched)
            break;
        s.state = STOPPING;
        s.requested_mode = s.active_mode == APPLE ? GOOGLE : APPLE;
        s.timer_generation++;
        s.operation_id++;
        return (transition){s, HALT};
    case STOPPED:
        if (s.state != STOPPING)
            break;
        s.active_mode = NONE;
        s.state = s.stop_latched ? IDLE : READY;
        return (transition){s, s.stop_latched ? NO_ACTION : CONTINUE};
    default:
        break;
    }
    return (transition){s, NO_ACTION};
}
