#pragma once
#include <stdint.h>
#include <stdbool.h>
#include <stddef.h>
typedef enum { NONE, APPLE, GOOGLE, UNKNOWN } mode_t_df;
typedef enum { PUBLIC_ADDRESS, STATIC_ADDRESS } address_policy;
typedef struct {
    mode_t_df mode;
    address_policy policy;
    uint8_t address[6]; // NimBLE least significant byte first
    uint8_t data[31];
    size_t length;
} advertisement;
bool protocol_build(mode_t_df kind, const uint8_t *input, size_t n, advertisement *out);
