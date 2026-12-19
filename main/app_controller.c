#include "app_controller.h"
#include <limits.h>

// Only the controller task calls these functions. BLE callbacks never touch s.
static settings cfg;
static app_state s;
static advertisement ads[3];
static app_event expiry;
static uint32_t due;
static bool armed;

app_state snapshot(void) { return s; }
static action dispatch(app_event e) {
    transition t = fsm_step(s, e);
    s = t.next;
    return t.command;
}
static action emit(event_type type) { return dispatch(event_for(&s, type)); }

void controller_fault(stage where, int error) {
    armed = false;
    app_event e = event_for(&s, FAILED);
    e.where = where;
    e.error = error ? error : -1;
    dispatch(e);
    if (where != STOP) {
        int rc = radio_stop();
        s.active_mode = rc ? UNKNOWN : NONE;
        if (rc) {
            s.last_stage = STOP;
            s.error = rc;
        }
    }
    indicator(s.active_mode != NONE);
}

static int stop(void);

static void execute(action cmd) {
    // One synchronous driver result per step. A pending STOP/RESET wins
    // before every new operation, including restart after a successful stop.
    while (cmd != NO_ACTION) {
        if (cfg.interrupted())
            return;
        if (button_down()) {
            stop();
            return;
        }
        int rc;
        const advertisement *ad = &ads[s.requested_mode];
        switch (cmd) {
        case CONTINUE:
            cmd = emit(ADVANCE);
            break;
        case APPLY:
            rc = radio_configure(ad);
            if (rc) {
                controller_fault(CONFIGURE, rc);
                return;
            }
            cmd = emit(CONFIGURED);
            break;
        case BEGIN_ADV:
            rc = radio_start(ad, s.operation_id);
            if (rc) {
                controller_fault(START, rc);
                return;
            }
            cmd = emit(STARTED);
            indicator(true);
            if (s.dual) {
                expiry = event_for(&s, EXPIRED);
                due = cfg.millis() + cfg.dwell_ms;
                armed = true;
            }
            break;
        case HALT:
            rc = radio_stop();
            if (rc) {
                controller_fault(STOP, rc);
                return;
            }
            indicator(false);
            cmd = emit(STOPPED);
            break;
        case VERIFY_INACTIVE:
            if (radio_active())
                controller_fault(HOST, -1);
            return;
        default:
            return;
        }
    }
}

static record_status load(mode_t_df k, bool enabled, int *error) {
    record r = {0};
    record_status status = storage_load(k, &r);
    ads[k] = (advertisement){0};
    if (!enabled && status != LAYOUT_ERROR && status != MISSING)
        return EMPTY;
    if (r.error && !*error)
        *error = r.error;
    if (status == VALID && !protocol_build(k, r.bytes, r.length, &ads[k]))
        return INVALID;
    return status;
}

static void validate(bool stopped) {
    armed = false;
    s.state = VALIDATING;
    s.requested_mode = NONE;
    s.active_mode = NONE;
    s.stop_latched = stopped;
    app_event e = event_for(&s, CHECKED);
    s.apple = load(APPLE, cfg.apple, &e.error);
    s.google = load(GOOGLE, cfg.google, &e.error);
    action cmd = dispatch(e);
    if (s.state != ERROR_STATE && s.apple == VALID && !cfg.lab_static) {
        controller_fault(POLICY, -2);
        return;
    }
    execute(cmd);
}

void controller_init(settings config) {
    cfg = config;
    armed = false;
    s = (app_state){.state = BOOT, .stop_latched = true};
    bool stopped = true;
    int rc = latch_read(&stopped);
    if (rc) {
        controller_fault(PERSIST, rc);
        return;
    }
    validate(stopped);
}

static int stop(void) {
    armed = false;
    emit(USER_STOP);
    int rc = radio_stop();
    int saved = latch_write(true);
    if (rc) {
        controller_fault(STOP, rc);
        return rc;
    }
    emit(STOPPED);
    indicator(false);
    if (saved) {
        controller_fault(PERSIST, saved);
        return saved;
    }
    s.last_stage = NO_STAGE;
    s.error = 0;
    return 0;
}

int controller_request(local_command command) {
    if (command == CMD_STATUS)
        return 0;
    if (command == CMD_STOP)
        return stop();
    if (command != CMD_RESUME && command != CMD_VALIDATE)
        return -3;
    if ((s.state != IDLE && s.state != UNCONFIGURED && s.state != ERROR_STATE) || radio_active())
        return -4;
    if (command == CMD_RESUME && (!s.synced || !radio_synced() || button_down()))
        return -4;
    bool previous;
    int rc = latch_read(&previous);
    if (!rc)
        rc = latch_write(true);
    if (rc) {
        controller_fault(PERSIST, rc);
        return rc;
    }
    validate(command == CMD_VALIDATE);
    if (s.state == ERROR_STATE)
        return s.error;
    if (command == CMD_VALIDATE)
        return 0;
    if (cfg.interrupted() || button_down()) {
        stop();
        return -5;
    }
    if (s.state == IDLE && s.stop_latched)
        return -5;
    if (s.state != ACTIVE)
        return -6;
    rc = latch_write(false);
    if (rc) {
        controller_fault(PERSIST, rc);
        latch_write(true);
        return rc;
    }
    if (cfg.interrupted() || button_down()) {
        stop();
        return -5;
    }
    return 0;
}

void controller_notice(ble_notice type, uint32_t operation, int error) {
    if (type == HOST_RESET) {
        armed = false;
        emit(RESET_HOST);
        if (s.state != ERROR_STATE) {
            s.last_stage = HOST;
            s.error = error;
        }
    } else if (type == HOST_SYNC) {
        if (s.synced || !radio_synced())
            return;
        if (radio_active()) {
            s.synced = true;
            controller_fault(HOST, -1);
            return;
        }
        indicator(false);
        execute(emit(SYNCED));
    } else if (operation == s.operation_id && s.state == ACTIVE) {
        controller_fault(GAP, error);
    } else
        s.stale++;
}

// A single task-owned deadline needs no timer service queue or callback.
uint32_t controller_wait(void) {
    if (!armed)
        return UINT32_MAX;
    uint32_t now = cfg.millis();
    return deadline_due(now, due) ? 0 : due - now;
}
void controller_tick(void) {
    if (armed && !controller_wait()) {
        armed = false;
        execute(dispatch(expiry));
    }
}
