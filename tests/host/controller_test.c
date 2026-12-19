#include "app_controller.h"
#include <assert.h>
#include <string.h>

static record_status slots[3];
static uint32_t now;
static bool pressed, saved, active, cancel, stop_on_config, read_fail, write_fail;
static unsigned starts, configs, stops;
static stage failure;
static uint32_t millis(void) { return now; }
static bool interrupted(void) { return cancel; }
static settings cfg = {true, true, true, 1500, interrupted, millis};

record_status storage_load(mode_t_df k, record *r) {
    r->length = k == APPLE ? 28 : 20;
    memset(r->bytes, 1, r->length);
    return slots[k];
}
bool radio_active(void) { return active; }
bool radio_synced(void) { return true; }
int radio_stop(void) {
    if (active)
        stops++;
    if (active && failure == STOP)
        return -11;
    active = false;
    return 0;
}
int radio_configure(const advertisement *ad) {
    assert(!active && ad->length == 31);
    configs++;
    if (stop_on_config)
        cancel = true;
    return failure == CONFIGURE ? -12 : 0;
}
int radio_start(const advertisement *ad, uint32_t op) {
    assert(!active && ad->mode == snapshot().requested_mode && op == snapshot().operation_id);
    starts++;
    if (failure == START)
        return -13;
    active = true;
    return 0;
}
int latch_read(bool *out) {
    *out = saved;
    return read_fail ? -14 : 0;
}
int latch_write(bool value) {
    if (write_fail)
        return -15;
    saved = value;
    return 0;
}
bool button_down(void) { return pressed; }
void indicator(bool on) { (void)on; }
static void boot(void) {
    active = false;
    starts = configs = stops = 0;
    controller_init(cfg);
    controller_notice(HOST_SYNC, 0, 0);
    controller_notice(HOST_SYNC, 0, 0);
}

int main(void) {
    assert(parse_command("status") == CMD_STATUS && parse_command("stop") == CMD_STOP);
    assert(parse_command("validate") == CMD_VALIDATE && parse_command("resume") == CMD_RESUME);
    assert(parse_command("resume ") == CMD_INVALID);
    for (record_status a = EMPTY; a <= CORRUPTED; a++)
        for (record_status g = EMPTY; g <= CORRUPTED; g++) {
            slots[APPLE] = a;
            slots[GOOGLE] = g;
            saved = false;
            boot();
            assert(starts == (unsigned)(a <= VALID && g <= VALID && (a || g)));
            assert(!stops);
        }
    slots[APPLE] = slots[GOOGLE] = VALID;
    cfg.lab_static = false;
    boot();
    assert(!starts && snapshot().last_stage == POLICY);
    cfg.apple = false;
    boot();
    assert(active && snapshot().active_mode == GOOGLE && controller_wait() == UINT32_MAX);
    slots[APPLE] = MISSING;
    boot();
    assert(!starts);
    slots[APPLE] = VALID;
    cfg.apple = cfg.lab_static = true;
    now = UINT32_MAX - 900;
    boot();
    assert(active && starts == 1);
    for (unsigned i = 0; i < 10000; i++) {
        uint32_t op = snapshot().operation_id;
        now += 1499;
        controller_tick();
        assert(starts == i + 1 && controller_wait() == 1);
        now += i == 7 ? 123456 : 1;
        controller_tick();
        assert(active && starts == i + 2 && stops == i + 1 && controller_wait() == 1500);
        controller_notice(ADV_COMPLETE, op, -123);
        assert(snapshot().state == ACTIVE);
    }
    for (stage st = CONFIGURE; st <= STOP; st++) {
        failure = NO_STAGE;
        boot();
        failure = st;
        now += 1500;
        controller_tick();
        assert(snapshot().state == ERROR_STATE && snapshot().last_stage == st);
        assert(starts == (st == START ? 2u : 1u));
        assert(configs == (st == STOP ? 1u : 2u));
        assert(snapshot().active_mode == (st == STOP ? UNKNOWN : NONE));
        assert(controller_wait() == UINT32_MAX);
    }
    failure = NO_STAGE;
    boot();
    controller_notice(ADV_COMPLETE, snapshot().operation_id, 71);
    assert(!active && snapshot().last_stage == GAP);
    assert(controller_request(CMD_RESUME) == 0);
    assert(controller_request(CMD_VALIDATE) == -4);
    controller_fault(QUEUE, -77);
    assert(!active && snapshot().error == -77);
    assert(controller_request(CMD_STOP) == 0 && saved);
    boot();
    assert(!active);
    assert(!controller_request(CMD_VALIDATE) && !active && saved);
    stop_on_config = true;
    assert(controller_request(CMD_RESUME) == -5 && !active && saved);
    stop_on_config = cancel = false;
    assert(!controller_request(CMD_RESUME) && active && !saved);
    active = false;
    controller_notice(HOST_RESET, 0, 9);
    assert(snapshot().state == WAIT_SYNC && controller_wait() == UINT32_MAX);
    controller_notice(HOST_SYNC, 0, 0);
    assert(active);
    pressed = true;
    now += 1500;
    controller_tick();
    assert(saved && !active && snapshot().state == IDLE);
    pressed = false;
    assert(!controller_request(CMD_RESUME));
    write_fail = true;
    assert(controller_request(CMD_STOP) == -15 && !active && snapshot().stop_latched);
    read_fail = true;
    boot();
    assert(!active && snapshot().error == -14);
    read_fail = write_fail = false;
    for (int i = 0; i < 100; i++) {
        saved = false;
        boot();
        now += 1500;
        assert(controller_request(CMD_STOP) == 0);
        controller_tick();
        assert(!active && saved && controller_wait() == UINT32_MAX && starts == 1);
    }
}
