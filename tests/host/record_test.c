#include "storage.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>
static uint8_t flash[4096];
static int read_block(const void *ctx, size_t off, void *dst, size_t n) {
    if (ctx && off == 256)
        return -42;
    memcpy(dst, flash + off, n);
    return 0;
}
int main(int argc, char **argv) {
    assert(argc == 2);
    FILE *f = fopen(argv[1], "r");
    assert(f);
    record r;
    for (mode_t_df k = APPLE; k <= GOOGLE; k++) {
        size_t n = k == APPLE ? 28 : 20;
        uint8_t buf[41] = {0};
        for (size_t i = 0; i < n + 12; i++)
            assert(fscanf(f, "%2hhx", &buf[i]) == 1);
        assert(record_decode(k, buf, n + 12, &r) == VALID && r.length == n &&
               !memcmp(r.bytes, buf, n));
        for (size_t i = 0; i < n + 12; i++) {
            buf[i] ^= 1;
            record_status expected =
                (i < n || i >= n + 8) ? CORRUPTED : (i == n + 4 ? UNSUPPORTED_VERSION : INVALID);
            assert(record_decode(k, buf, n + 12, &r) == expected && !r.length &&
                   !memcmp(r.bytes, (uint8_t[28]){0}, 28));
            buf[i] ^= 1;
        }
        assert(record_decode(k, buf, n + 11, &r) == INVALID);
        assert(record_decode(k, buf, n + 13, &r) == INVALID);
        memset(flash, 0, 4096);
        assert(record_partition(k, read_block, NULL, &r) == INVALID);
        memset(flash, 255, 4096);
        assert(record_partition(k, read_block, NULL, &r) == EMPTY);
        memcpy(flash, buf, n);
        assert(record_partition(k, read_block, NULL, &r) == MIGRATION_REQUIRED);
        flash[n] = 'D';
        assert(record_partition(k, read_block, NULL, &r) == INVALID);
        memcpy(flash, buf, n + 12);
        assert(record_partition(k, read_block, NULL, &r) == VALID);
        flash[4095] = 0;
        assert(record_partition(k, read_block, NULL, &r) == INVALID);
        assert(record_partition(k, read_block, f, &r) == READ_ERROR && r.error == -42);
    }
    fclose(f);
}
