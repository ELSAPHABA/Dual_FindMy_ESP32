// T14: restart the real controller after every simulated erase/write boundary.
#include "app_controller.h"
#include <assert.h>
#include <string.h>
#include <stdio.h>
static uint8_t flash[2][4096], backup[2][4096], replacement[2][40];
static unsigned starts;
static bool stopped;
static int read_at(const void *ctx, size_t off, void *dst, size_t n) {
    memcpy(dst, (const uint8_t *)ctx + off, n);
    return 0;
}
record_status storage_load(mode_t_df k, record *out) {
    return record_partition(k, read_at, flash[k - 1], out);
}
int latch_read(bool *out) {
    *out = stopped;
    return 0;
}
int latch_write(bool value) {
    stopped = value;
    return 0;
}
int radio_start(const advertisement *ad, uint32_t op) {
    (void)ad;
    (void)op;
    starts++;
    return 0;
}
int radio_configure(const advertisement *ad) {
    (void)ad;
    return 0;
}
bool radio_active(void) { return false; }
bool radio_synced(void) { return true; }
int radio_stop(void) { return 0; }
bool button_down(void) { return false; }
void indicator(bool on) { (void)on; }
static uint32_t millis(void) { return 0; }
static void restart(void) {
    controller_init((settings){true, true, true, 1500, button_down, millis});
    controller_notice(HOST_SYNC, 0, 0);
    assert(!starts && snapshot().stop_latched);
}
int main(int argc, char **argv) {
    assert(argc == 2);
    FILE *f = fopen(argv[1], "r");
    assert(f);
    memset(flash, 255, sizeof flash);
    for (int i = 0; i < 2; i++) {
        for (int j = 0; j < (i ? 32 : 40); j++)
            assert(fscanf(f, "%2hhx", &replacement[i][j]) == 1);
    }
    fclose(f);
    memcpy(flash[0], replacement[0], 40);
    memcpy(backup, flash, sizeof flash);
    assert(!controller_request(CMD_STOP) && stopped);
    for (int slot = 0; slot < 2; slot++) {
        memset(flash[slot], 255, 4096);
        restart();
        for (int j = 0; j < (slot ? 32 : 40); j++) {
            flash[slot][j] = replacement[slot][j];
            restart();
        }
    }
    assert(snapshot().state == IDLE && snapshot().dual);
    memcpy(flash, backup, sizeof flash);
    restart();
    assert(!memcmp(backup, flash, sizeof flash) && !snapshot().dual && snapshot().state == IDLE);
}
