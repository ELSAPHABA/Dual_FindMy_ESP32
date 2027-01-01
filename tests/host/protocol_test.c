#include "protocol.h"
#include <assert.h>
#include <string.h>

int main(void) {
    uint8_t k[28];
    advertisement ad;
    for (int i = 0; i < 28; i++)
        k[i] = i;
    const uint8_t expected[31] = {0x02, 0x01, 0x06, 0x19, 0x16, 0xaa, 0xfe, 0x41, 0,  1,  2,
                                  3,    4,    5,    6,    7,    8,    9,    10,   11, 12, 13,
                                  14,   15,   16,   17,   18,   19,   0,    0,    0};
    assert(protocol_build(GOOGLE, k, 20, &ad));
    assert(ad.policy == PUBLIC_ADDRESS && ad.length == 31 && !memcmp(expected, ad.data, 31));
    assert(ad.data[0] + ad.data[3] + 2 == 29);
    for (int i = 0; i < 256; i++) {
        k[0] = i;
        uint8_t apple[31] = {30, 255, 76, 0,  18, 25, 0,  6,  7,  8,  9,  10, 11, 12,     13, 14,
                             15, 16,  17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, i / 64, 0};
        uint8_t addr[6] = {5, 4, 3, 2, 1, 192 + i % 64};
        assert(protocol_build(APPLE, k, sizeof k, &ad));
        assert(ad.policy == STATIC_ADDRESS && ad.length == 31 && !memcmp(apple, ad.data, 31));
        assert(!memcmp(addr, ad.address, 6));
    }
    memset(k, 0, 6);
    assert(!protocol_build(APPLE, k, 28, &ad));
    memset(k, 255, 6);
    assert(!protocol_build(APPLE, k, 28, &ad));
    assert(!protocol_build(GOOGLE, k, 28, &ad) && !ad.length);
}
