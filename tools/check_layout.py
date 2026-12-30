"""Check the standard CSV, compiled table, final config and OTA image together."""

import csv
import hashlib
import struct
import sys
from pathlib import Path

EXPECTED = [
    ("nvs", "data", "nvs", 0x9000, 0x5000),
    ("phy_init", "data", "phy", 0xE000, 0x1000),
    ("otadata", "data", "ota", 0x10000, 0x2000),
    ("ota_0", "app", "ota_0", 0x20000, 0x100000),
    ("ota_1", "app", "ota_1", 0x120000, 0x100000),
    ("key_apple", "data", "", 0x220000, 4096),
    ("key_google", "data", "", 0x221000, 4096),
]


def check_table(csv_file: Path, table: bytes) -> None:
    rows = []
    for row in csv.reader(csv_file.read_text().splitlines(), skipinitialspace=True):
        if not row or row[0].startswith("#"):
            continue
        name, kind, sub, offset, length, flags = [v.strip() for v in row]
        if flags:
            raise ValueError("unexpected flags")
        n = int(length[:-1]) << 20 if length.endswith("M") else int(length, 0)
        rows.append((name, kind, sub, int(offset, 0), n))
    if sorted(rows) != sorted(EXPECTED):
        raise ValueError("nonstandard layout")
    for i, (name, kind, sub, offset, length) in enumerate(rows):
        subtype = {"nvs": 2, "phy": 1, "ota": 0, "ota_0": 16, "ota_1": 17, "": 6}[sub]
        entry = struct.pack(
            "<HBBII16sI",
            0x50AA,
            int(kind == "data"),
            subtype,
            offset,
            length,
            name.encode(),
            0,
        )
        if table[i * 32 : (i + 1) * 32] != entry:
            raise ValueError(f"binary mismatch: {name}")
    end = len(rows) * 32
    checksum = hashlib.md5(table[:end], usedforsecurity=False).digest()
    if table[end:] != b"\xeb\xeb" + b"\xff" * 14 + checksum + b"\xff" * (
        0xC00 - end - 32
    ):
        raise ValueError("table checksum or padding")


def check(csv_file: Path, table: bytes, config: str, size: int, target: str) -> None:
    check_table(csv_file, table)
    options = {
        f'CONFIG_IDF_TARGET="{target}"',
        'CONFIG_ESPTOOLPY_FLASHSIZE="4MB"',
        'CONFIG_PARTITION_TABLE_FILENAME="partitions_dual.csv"',
        "CONFIG_BT_NIMBLE_ENABLED=y",
        "CONFIG_BT_NIMBLE_ROLE_BROADCASTER=y",
        "CONFIG_PARTITION_TABLE_OFFSET=0x8000",
        "CONFIG_COMPILER_OPTIMIZATION_SIZE=y",
    }
    if options.difference(config.splitlines()) or not 0 < size <= 0x100000:
        raise ValueError("invalid configuration or OTA slot overflow")


if __name__ == "__main__":
    out = Path(sys.argv[1])
    size = (out / "dual_findmy_esp32.bin").stat().st_size
    check(
        Path("partitions_dual.csv"),
        (out / "partition_table/partition-table.bin").read_bytes(),
        (out / "sdkconfig").read_text(),
        size,
        sys.argv[2],
    )
    print(sys.argv[2], "app bytes", size, "OTA space left", 0x100000 - size)
