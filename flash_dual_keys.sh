#!/bin/bash
PORT=/dev/ttyS0
BAUDRATE=921600
VENV_DIR="$(pwd)/venv"
APPLE_B64=""
GOOGLE_HEX="" # 40 hex chars -> 20 bytes


while [[ $# -gt 0 ]]; do
case "$1" in
-p|--port) PORT="$2"; shift 2;;
-s|--slow) BAUDRATE=115200; shift;;
-v|--venvdir) VENV_DIR="$2"; shift 2;;
--apple) APPLE_B64="$2"; shift 2;;
--google) GOOGLE_HEX="$2"; shift 2;;
-h|--help)
echo "Usage: $0 --apple <PUBKEY_BASE64> [--google <EID_40_HEX>] [-p PORT] [-s] [-v VENV]"; exit 0 ;;
*) echo "Unknown arg $1"; exit 1;;
esac
done


[[ -z "$APPLE_B64" && -z "$GOOGLE_HEX" ]] && { echo "Provide at least one key"; exit 1; }
[[ ! -e "$PORT" ]] && { echo "$PORT not found"; exit 1; }


# Python env for esptool
if [[ ! -d "$VENV_DIR" ]]; then
python3 -m venv "$VENV_DIR"
source "$VENV_DIR/bin/activate"
pip install --upgrade pip esptool
else
source "$VENV_DIR/bin/activate"
fi


APPLE_BIN="apple.key"
GOOGLE_BIN="google.key"


# Prepare Apple key (28 raw bytes from base64)
if [[ -n "$APPLE_B64" ]]; then
echo "$APPLE_B64" | python3 -m base64 -d - > "$APPLE_BIN"
[[ $(stat -c%s "$APPLE_BIN" 2>/dev/null || stat -f%z "$APPLE_BIN") -ge 28 ]] || { echo "Apple key decode failed"; exit 1; }
fi


# Prepare Google key (20 raw bytes from 40-hex string)
if [[ -n "$GOOGLE_HEX" ]]; then
python3 - "$GOOGLE_HEX" "$GOOGLE_BIN" <<'PY'
import sys,binascii
hexstr=sys.argv[1].strip().lower()
if hexstr.startswith('0x'): hexstr=hexstr[2:]
if len(hexstr)!=40: raise SystemExit('Need 40 hex chars (20 bytes)')
open(sys.argv[2],'wb').write(binascii.unhexlify(hexstr))
PY
fi


# Erase NVS (optional, mirrors OpenHaystack script)
esptool.py --after no_reset --port "$PORT" erase_region 0x9000 0x5000


# Flash bootloader/partitions/app
esptool.py --before no_reset --baud $BAUDRATE --port "$PORT" \
write_flash 0x1000 build/bootloader/bootloader.bin \
0x8000 build/partition_table/partition-table.bin \
0x10000 build/dual_findmy.bin


# Write keys into dedicated partitions
[[ -f "$APPLE_BIN" ]] && esptool.py --port "$PORT" write_flash 0xE000 "$APPLE_BIN"
[[ -f "$GOOGLE_BIN" ]] && esptool.py --port "$PORT" write_flash 0xF000 "$GOOGLE_BIN"


echo "Done."