#pragma once
#include "protocol.h"
typedef enum {
    EMPTY,
    VALID,
    MISSING,
    LAYOUT_ERROR,
    READ_ERROR,
    INVALID,
    MIGRATION_REQUIRED,
    UNSUPPORTED_VERSION,
    CORRUPTED
} record_status;
typedef struct {
    uint8_t bytes[28];
    size_t length;
    int error;
} record;
typedef int (*read_fn)(const void *, size_t, void *, size_t);
record_status record_decode(mode_t_df kind, const uint8_t *bytes, size_t len, record *out);
record_status record_partition(mode_t_df kind, read_fn read, const void *ctx, record *out);
record_status storage_load(mode_t_df kind, record *out);
