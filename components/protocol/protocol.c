#include "protocol.h"
#include <string.h>

bool protocol_build(mode_t_df kind, const uint8_t *input, size_t n, advertisement *out) {
    if (!out)
        return false;
    *out = (advertisement){0};
    if (!input || !((kind == APPLE && n == 28) || (kind == GOOGLE && n == 20)))
        return false;
    unsigned any = 0, all = 255;
    for (size_t i = 0; i < n; i++) {
        any |= input[i];
        all &= input[i];
    }
    if (!any || all == 255)
        return false;
    if (kind == APPLE) {
        // The 46 random bits of a static BLE address must not be constant.
        unsigned any_bit = input[0] & 0x3f, all_bits = input[0] | 0xc0;
        for (unsigned i = 1; i < 6; i++) {
            any_bit |= input[i];
            all_bits &= input[i];
        }
        if (!any_bit || all_bits == 255)
            return false;
        uint8_t prefix[] = {0x1e, 0xff, 0x4c, 0, 0x12, 0x19, 0};
        memcpy(out->data, prefix, sizeof prefix);
        memcpy(out->data + 7, input + 6, 22);
        out->data[29] = input[0] >> 6;
        out->policy = STATIC_ADDRESS;
        for (int i = 0; i < 6; i++)
            out->address[5 - i] = input[i];
        out->address[5] |= 0xc0;
    } else {
        uint8_t prefix[] = {2, 1, 6, 0x19, 0x16, 0xaa, 0xfe, 0x41};
        memcpy(out->data, prefix, sizeof prefix);
        memcpy(out->data + 8, input, 20);
        out->policy = PUBLIC_ADDRESS;
    }
    out->length = sizeof out->data;
    out->mode = kind;
    return true;
}
