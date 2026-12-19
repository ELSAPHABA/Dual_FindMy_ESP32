#include "storage.h"
#include <string.h>

static size_t data_len(mode_t_df k) { return k == APPLE ? 28 : k == GOOGLE ? 20 : 0; }
static bool uniform(const uint8_t *p, size_t n, uint8_t value) {
    for (size_t i = 0; i < n; i++)
        if (p[i] != value)
            return false;
    return true;
}

static uint32_t crc32(const uint8_t *p, size_t n) {
    uint32_t crc = UINT32_MAX;
    while (n--) {
        crc ^= *p++;
        for (int bit = 0; bit < 8; bit++)
            crc = (crc >> 1) ^ ((crc & 1) ? 0xedb88320u : 0u);
    }
    return ~crc;
}

record_status record_decode(mode_t_df k, const uint8_t *p, size_t len, record *out) {
    if (!out)
        return INVALID;
    *out = (record){0};
    size_t n = data_len(k);
    if (!n || !p || len != n + 12)
        return INVALID;
    if (uniform(p, len, 255))
        return EMPTY;
    if (uniform(p, n, 0) || uniform(p, n, 255) || memcmp(p + n, "DFMK", 4) || p[n + 5] != k ||
        p[n + 6] != n || p[n + 7])
        return INVALID;
    if (p[n + 4] != 1)
        return UNSUPPORTED_VERSION;
    uint32_t check = crc32(p, n + 8);
    for (unsigned i = 0; i < 4; i++)
        if (p[n + 8 + i] != (uint8_t)(check >> (8 * i)))
            return CORRUPTED;
    memcpy(out->bytes, p, n);
    out->length = n;
    return VALID;
}

record_status record_partition(mode_t_df k, read_fn read, const void *ctx, record *out) {
    if (!out)
        return INVALID;
    *out = (record){0};
    size_t n = data_len(k);
    if (!n || !read)
        return INVALID;
    uint8_t buf[128], front[40];
    bool clean = true;
    for (size_t off = 0; off < 4096; off += sizeof buf) {
        out->error = read(ctx, off, buf, sizeof buf);
        if (out->error)
            return READ_ERROR;
        size_t skip = off ? 0 : n + 12;
        if (!off)
            memcpy(front, buf, skip);
        if (!uniform(buf + skip, sizeof buf - skip, 255))
            clean = false;
    }
    if (!clean)
        return INVALID;
    if (uniform(front + n, 12, 255) && !uniform(front, n, 0) && !uniform(front, n, 255))
        return MIGRATION_REQUIRED;
    return record_decode(k, front, n + 12, out);
}
