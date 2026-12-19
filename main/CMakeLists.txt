idf_component_register(
  SRCS "Dual_FindMy_ESP32.c"
  INCLUDE_DIRS "."
  REQUIRES nvs_flash esp_partition
  PRIV_REQUIRES bt protocol
)
