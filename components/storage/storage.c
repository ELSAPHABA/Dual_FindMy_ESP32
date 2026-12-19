#include "storage.h"
#include "esp_partition.h"

static int read_block(const void *ctx, size_t offset, void *dst, size_t size) {
    return esp_partition_read(ctx, offset, dst, size);
}
record_status storage_load(mode_t_df k, record *out) {
    if (!out)
        return INVALID;
    *out = (record){0};
    if (k != APPLE && k != GOOGLE)
        return INVALID;
    const char *name = k == APPLE ? "key_apple" : "key_google";
    esp_partition_iterator_t it =
        esp_partition_find(ESP_PARTITION_TYPE_ANY, ESP_PARTITION_SUBTYPE_ANY, name);
    if (!it)
        return MISSING;
    const esp_partition_t *p = esp_partition_get(it);
    it = esp_partition_next(it);
    if (it) {
        esp_partition_iterator_release(it);
        return LAYOUT_ERROR;
    }
    if (p->type != ESP_PARTITION_TYPE_DATA || p->subtype != 6 || p->size != 4096 ||
        p->address != (k == APPLE ? 0x220000 : 0x221000))
        return LAYOUT_ERROR;
    return record_partition(k, read_block, p, out);
}
