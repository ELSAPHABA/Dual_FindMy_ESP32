#include "app_fsm.h"
#include <assert.h>
static app_state s;
static action send_event(event_type e) {
    transition t = fsm_step(s, event_for(&s, e));
    s = t.next;
    return t.command;
}
static void load(record_status a, record_status g) {
    s = (app_state){.state = VALIDATING, .apple = a, .google = g};
    assert(send_event(CHECKED) == ((a > VALID || g > VALID) ? VERIFY_INACTIVE : NO_ACTION));
}
static void start(void) {
    assert(send_event(ADVANCE) == APPLY);
    assert(send_event(CONFIGURED) == BEGIN_ADV);
    assert(send_event(STARTED) == NO_ACTION);
}
int main(void) {
    for (record_status a = EMPTY; a <= CORRUPTED; a++)
        for (record_status g = EMPTY; g <= CORRUPTED; g++) {
            load(a, g);
            if (a > VALID || g > VALID)
                assert(s.state == ERROR_STATE && send_event(SYNCED) == NO_ACTION);
            else if (!a && !g)
                assert(s.state == UNCONFIGURED && send_event(SYNCED) == NO_ACTION);
            else {
                assert(send_event(SYNCED) == CONTINUE);
                start();
                assert(s.active_mode == (a ? APPLE : GOOGLE));
                assert(send_event(SYNCED) == NO_ACTION);
                if (!s.dual)
                    assert(send_event(EXPIRED) == NO_ACTION);
            }
        }
    load(VALID, VALID);
    send_event(SYNCED);
    start();
    uint32_t now = UINT32_MAX - 500;
    for (int i = 0; i < 10000; i++) {
        assert(s.active_mode == (i % 2 ? GOOGLE : APPLE));
        uint32_t due = now + 1500;
        assert(!deadline_due(now + 1499, due) && deadline_due(now + 1500, due));
        now = due + (i == 5 ? 50000 : 0);
        app_event old = event_for(&s, EXPIRED);
        assert(send_event(EXPIRED) == HALT && send_event(STOPPED) == CONTINUE);
        start();
        assert(fsm_step(s, old).command == NO_ACTION);
    }
    app_event tick = event_for(&s, EXPIRED);
    assert(send_event(USER_STOP) == HALT);
    assert(fsm_step(s, tick).command == NO_ACTION);
    assert(send_event(STOPPED) == NO_ACTION && s.state == IDLE);
    send_event(RESET_HOST);
    assert(send_event(SYNCED) == NO_ACTION && s.stop_latched);
    load(VALID, EMPTY);
    send_event(SYNCED);
    send_event(ADVANCE);
    app_event late = event_for(&s, STARTED);
    send_event(RESET_HOST);
    assert(fsm_step(s, late).command == VERIFY_INACTIVE);
    assert(send_event(SYNCED) == CONTINUE);
    for (stage st = STORAGE; st <= QUEUE; st++) {
        load(VALID, VALID);
        send_event(SYNCED);
        send_event(ADVANCE);
        app_event err = event_for(&s, FAILED);
        err.where = st;
        err.error = -7;
        transition t = fsm_step(s, err);
        s = t.next;
        assert(s.state == ERROR_STATE && s.error == -7 && s.last_stage == st && s.stop_latched);
        assert(send_event(ADVANCE) == NO_ACTION && send_event(EXPIRED) == NO_ACTION);
        if (st == STOP)
            assert(s.active_mode == UNKNOWN);
    }
}
