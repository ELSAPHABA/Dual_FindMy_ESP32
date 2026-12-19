#include "device_manager.h"
#include "driver/gpio.h"
#include "nvs.h"
#include "sdkconfig.h"
static nvs_handle_t handle;
int device_init(void) {
#if CONFIG_DFM_STOP_GPIO >= 0
    if (!GPIO_IS_VALID_GPIO(CONFIG_DFM_STOP_GPIO) || CONFIG_DFM_STOP_GPIO == CONFIG_DFM_LED_GPIO)
        return ESP_ERR_INVALID_ARG;
    gpio_config_t stop = {.pin_bit_mask = 1ULL << CONFIG_DFM_STOP_GPIO,
                          .mode = GPIO_MODE_INPUT,
                          .pull_up_en = GPIO_PULLUP_ENABLE};
    int rc = gpio_config(&stop);
    if (rc)
        return rc;
#endif
#if CONFIG_DFM_LED_GPIO >= 0
    if (!GPIO_IS_VALID_OUTPUT_GPIO(CONFIG_DFM_LED_GPIO))
        return ESP_ERR_INVALID_ARG;
    gpio_config_t led = {.pin_bit_mask = 1ULL << CONFIG_DFM_LED_GPIO, .mode = GPIO_MODE_OUTPUT};
    int err = gpio_config(&led);
    if (err)
        return err;
    indicator(false);
#endif
    return nvs_open("dfm", NVS_READWRITE, &handle);
}
int latch_read(bool *stopped) {
    *stopped = true;
    uint8_t value = 1;
    int rc = nvs_get_u8(handle, "stopped", &value);
    if (rc == ESP_ERR_NVS_NOT_FOUND)
        return 0;
    if (rc)
        return rc;
    if (value > 1)
        return ESP_ERR_INVALID_STATE;
    *stopped = value;
    return 0;
}
int latch_write(bool stopped) {
    int rc = nvs_set_u8(handle, "stopped", stopped);
    if (rc)
        return rc;
    rc = nvs_commit(handle);
    if (rc)
        return rc;
    bool saved;
    rc = latch_read(&saved);
    if (rc)
        return rc;
    return saved == stopped ? 0 : ESP_ERR_INVALID_STATE;
}
bool button_down(void) {
#if CONFIG_DFM_STOP_GPIO >= 0
    return gpio_get_level(CONFIG_DFM_STOP_GPIO) == 0;
#else
    return false;
#endif
}
void indicator(bool active) {
#if CONFIG_DFM_LED_GPIO >= 0
    gpio_set_level(CONFIG_DFM_LED_GPIO, active);
#endif
}
