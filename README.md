# Dual_FindMy_ESP32

Partly forked from [seemoo-lab/openhaystack](https://github.com/seemoo-lab/openhaystack), [dchristl/macless-haystack](https://github.com/dchristl/macless-haystack), [leonboe1/GoogleFindMyTools](https://github.com/leonboe1/GoogleFindMyTools).

License follows `AGPL-3.0 license`, from [seemoo-lab/openhaystack](https://github.com/seemoo-lab/openhaystack), [dchristl/macless-haystack](https://github.com/dchristl/macless-haystack), [leonboe1/GoogleFindMyTools](https://github.com/leonboe1/GoogleFindMyTools).

## Build

Use ESP-IDF v5.5.2 with 4 MiB flash. In an activated shell, run
`bash tools/build.sh esp32` (or esp32c3, esp32c6, esp32h2). Each target
uses its own build directory and sdkconfig. The script rebuilds, reports
size and checks the generated partition table against partitions_dual.csv.
PlatformIO is a reference for esp32dev only. Do not flash 2 MiB devices.
