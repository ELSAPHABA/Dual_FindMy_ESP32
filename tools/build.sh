#!/usr/bin/env bash
set -eu
target=${1:?target required}
case "$target" in esp32|esp32c3|esp32c6|esp32h2) ;; *) exit 2;; esac
out="$PWD/build/$target"
mkdir -p "$out"
idf.py --version
for action in build build size; do
    idf.py -B "$out" -DIDF_TARGET="$target" -DSDKCONFIG="$out/sdkconfig" "$action"
done
python tools/check_layout.py "$out" "$target"
grep -E '^CONFIG_(IDF_TARGET=|ESPTOOLPY_FLASHSIZE=|PARTITION_TABLE_FILENAME|BT_NIMBLE_ROLE_|BTDM_CTRL_MODEM_SLEEP=|LOG_DEFAULT_LEVEL=|COMPILER_OPTIMIZATION_SIZE)' "$out/sdkconfig"
sha256sum "$out/dual_findmy_esp32.bin" "$out/partition_table/partition-table.bin"
