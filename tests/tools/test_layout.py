import hashlib
import struct
from pathlib import Path

import pytest

from tools.check_layout import check

ROOT = Path(__file__).parents[2]
CFG = """CONFIG_IDF_TARGET="esp32"
CONFIG_ESPTOOLPY_FLASHSIZE="4MB"
CONFIG_PARTITION_TABLE_FILENAME="partitions_dual.csv"
CONFIG_BT_NIMBLE_ENABLED=y
CONFIG_BT_NIMBLE_ROLE_BROADCASTER=y
CONFIG_PARTITION_TABLE_OFFSET=0x8000
CONFIG_COMPILER_OPTIMIZATION_SIZE=y
"""


def test_T13_table(tmp_path):
    csv = ROOT / "partitions_dual.csv"
    raw = b"".join(
        struct.pack("<HBBII16sI", 0x50AA, kind, sub, start, size, name, 0)
        for name, kind, sub, start, size in [
            (b"nvs", 1, 2, 0x9000, 0x5000),
            (b"phy_init", 1, 1, 0xE000, 4096),
            (b"otadata", 1, 0, 0x10000, 8192),
            (b"ota_0", 0, 16, 0x20000, 1 << 20),
            (b"ota_1", 0, 17, 0x120000, 1 << 20),
            (b"key_apple", 1, 6, 0x220000, 4096),
            (b"key_google", 1, 6, 0x221000, 4096),
        ]
    )
    table = (
        raw
        + b"\xeb\xeb"
        + b"\xff" * 14
        + hashlib.md5(raw, usedforsecurity=False).digest()
    ).ljust(3072, b"\xff")
    check(csv, table, CFG, 1 << 20, "esp32")
    for config, size, data in [
        (CFG, 1048577, table),
        (CFG.replace("4MB", "2MB"), 1, table),
        (CFG, 1, table[:-1]),
        (CFG, 1, b"\x00" + table[1:]),
    ]:
        with pytest.raises(ValueError):
            check(csv, data, config, size, "esp32")
    bad = tmp_path / "table.csv"
    for old, new in [
        ("key_google", "key_apple"),
        ("0x221000", "0x220000"),
        ("0x20000,", "0x21000,"),
    ]:
        bad.write_text(csv.read_text().replace(old, new))
        with pytest.raises(ValueError):
            check(bad, table, CFG, 1, "esp32")
