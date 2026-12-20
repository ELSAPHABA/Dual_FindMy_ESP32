"""Exclusive exports. Only the final marker makes a bundle consumable."""

import base64
import hashlib
import json
import os
import re
import secrets
import stat
import sys
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric import ec


def check_name(value: str) -> None:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value):
        raise ValueError("invalid name")
    if re.fullmatch(r"CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9]", value.upper()):
        raise ValueError("reserved name")


def private_directory(path: Path, *, reuse: bool = False) -> None:
    try:
        path.mkdir(mode=0o700)
    except FileExistsError:
        if not reuse:
            raise
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or getattr(info, "st_file_attributes", 0) & 1024:
        raise PermissionError
    if sys.platform == "win32":
        import win32api  # type: ignore[import]
        import win32security as sec  # type: ignore[import]

        token = sec.OpenProcessToken(win32api.GetCurrentProcess(), 8)
        owner = sec.GetTokenInformation(token, sec.TokenUser)[0]
        acl = sec.ACL()
        acl.AddAccessAllowedAceEx(sec.ACL_REVISION, 3, 0x1F01FF, owner)
        # Only adjust newly created, empty directories. Existing roots must be private.
        if not reuse:
            flags = (
                sec.DACL_SECURITY_INFORMATION | sec.PROTECTED_DACL_SECURITY_INFORMATION
            )
            sec.SetNamedSecurityInfo(
                str(path), sec.SE_FILE_OBJECT, flags, None, None, acl, None
            )
        sd = sec.GetNamedSecurityInfo(
            str(path),
            sec.SE_FILE_OBJECT,
            sec.OWNER_SECURITY_INFORMATION | sec.DACL_SECURITY_INFORMATION,
        )
        actual = sd.GetSecurityDescriptorDacl()
        if (
            sd.GetSecurityDescriptorOwner() != owner
            or not actual
            or any(actual.GetAce(i)[2] != owner for i in range(actual.GetAceCount()))
        ):
            raise PermissionError
    elif info.st_uid != os.geteuid() or info.st_mode & 0o077:
        raise PermissionError


def exclusive(path: Path, data: bytes) -> None:
    with open(path, "xb", opener=lambda p, f: os.open(p, f, 0o600)) as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    if path.read_bytes() != data:
        raise OSError


def pair() -> tuple[bytes, bytes]:
    key = ec.generate_private_key(ec.SECP224R1()).private_numbers()
    return key.private_value.to_bytes(28, "big"), key.public_numbers.x.to_bytes(
        28, "big"
    )


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def generate(prefix: str, count: int, yaml: str | None, private: bool) -> None:
    check_name(prefix)
    if yaml is not None:
        check_name(yaml)
    if not 1 <= count <= 50:
        raise ValueError
    root = Path("output")
    if not root.exists():
        private_directory(root)
    else:
        private_directory(root, reuse=True)
    folder = root / prefix
    private_directory(folder)
    device = folder / "device"
    private_directory(device)
    keys: list[str] = []
    public: list[bytes] = []
    lines: list[str] = []
    for _ in range(count):
        for _ in range(64):
            secret, data = pair()
            digest = b64(hashlib.sha256(data).digest())
            if "/" not in digest[:7]:
                break
        else:
            raise RuntimeError
        public.append(data)
        if private:
            keys.append(b64(secret))
            lines.append(
                f"Private key: {keys[-1]}\nAdvertisement key: {b64(data)}\nHashed adv key: {digest}\n"
            )
    exclusive(device / f"{prefix}_keyfile", bytes([count]) + b"".join(public))
    if yaml is not None:
        content = "keys:\n" + "".join(f'  - "{b64(p)}"\n' for p in public)
        exclusive(device / f"{prefix}_{yaml}.yaml", content.encode())
    if private:
        vault = folder / "private"
        private_directory(vault)
        item = {
            "id": secrets.randbelow(10000000),
            "name": prefix,
            "colorComponents": [0, 1, 0, 1],
            "privateKey": keys[-1],
            "additionalKeys": keys[:-1],
            "icon": "",
            "isActive": True,
        }
        exclusive(vault / f"{prefix}.keys", "".join(lines).encode())
        exclusive(vault / f"{prefix}_devices.json", json.dumps([item]).encode())
    exclusive(folder / "COMPLETE", b"")
