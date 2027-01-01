import struct
import zlib

SIZES = {"apple": 28, "google": 20}


def allowed(value: bytes) -> bool:
    return bool(value) and any(value) and value != b"\xff" * len(value)


def validate(kind: str, data: bytes) -> tuple[str, int | None]:
    n = SIZES[kind]
    if not data or len(data) != n + 12:
        return "INVALID", None
    if data == b"\xff" * len(data):
        return "EMPTY", None
    magic, version, tag, size, crc = struct.unpack("<4sBBHI", data[n:])
    if (
        not allowed(data[:n])
        or magic != b"DFMK"
        or tag != list(SIZES).index(kind) + 1
        or n != size
    ):
        return "INVALID", None
    if version != 1:
        return "UNSUPPORTED_VERSION", version
    if zlib.crc32(data[:-4]) != crc:
        return "CORRUPTED", version
    return "VALID", version
