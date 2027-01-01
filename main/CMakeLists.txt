idf_component_register(SRCS "app_main.c" "app_controller.c" "app_fsm.c"
    INCLUDE_DIRS "."
    PRIV_REQUIRES storage protocol device_manager ble_manager nvs_flash esp_timer esp_app_format)
