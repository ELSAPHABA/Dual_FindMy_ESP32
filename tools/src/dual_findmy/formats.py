import struct
import zlib

from .validation import SIZES, allowed, validate

FORMATS = ("apple-counted", "apple-raw", "google-raw")


def parse(fmt: str, data: bytes) -> list[bytes]:
    if fmt not in FORMATS or not data:
        raise ValueError
    n = SIZES[fmt.split("-")[0]]
    count = 1
    if fmt == "apple-counted":
        count, data = data[0], data[1:]
    if not 1 <= count <= 50 or len(data) != n * count:
        raise ValueError
    values = [data[i : i + n] for i in range(0, len(data), n)]
    if not all(allowed(v) for v in values):
        raise ValueError
    return values


def convert(fmt: str, data: bytes, index: int | None) -> bytes:
    items = parse(fmt, data)
    if index is None and len(items) == 1:
        index = 0
    if index is None or not 0 <= index < len(items):
        raise ValueError
    value = items[index]
    kind = fmt.split("-")[0]
    tag = list(SIZES).index(kind) + 1
    front = value + struct.pack("<4sBBH", b"DFMK", 1, tag, len(value))
    record = front + struct.pack("<I", zlib.crc32(front))
    if validate(kind, record) != ("VALID", 1):
        raise RuntimeError
    return record
