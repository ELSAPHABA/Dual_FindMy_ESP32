"""Inspect a DFMK board or replace selected key partitions only."""

import argparse
from contextlib import contextmanager, redirect_stdout
import hashlib
import io
from pathlib import Path
import re
import secrets
import sys
import time

from tools.src.dual_findmy.export import exclusive, private_directory
from tools.src.dual_findmy.validation import SIZES, validate
from tools.check_layout import EXPECTED, check_table

ROOT = Path(__file__).resolve().parent

OFFSETS = {
    name[4:]: start for name, _, _, start, _ in EXPECTED if name.startswith("key_")
}
EMPTY = b"\xff" * 4096


def slot(kind, data):
    size = SIZES[kind] + 12
    if data == EMPTY:
        return "0"
    if (
        len(data) != 4096
        or data[size:] != EMPTY[size:]
        or validate(kind, data[:size])[0] != "VALID"
    ):
        raise ValueError("Invalid slot")
    return "1"


def load(folder, mode, restore=False):
    if not (folder / "READY").is_file():
        raise ValueError("Incomplete bundle")
    result = {}
    for kind in OFFSETS if mode == "both" else (mode,):
        if restore:
            data = (folder / f"{kind}.bin").read_bytes()
        else:
            data = (folder / "device" / f"{kind}.dfmk").read_bytes()
            if validate(kind, data)[0] != "VALID":
                raise ValueError("Invalid DFMK")
            data = data.ljust(4096, b"\xff")
        slot(kind, data)
        result[kind] = data
    return result


class BoardError(Exception):
    pass


def require(ok, message):
    if not ok:
        raise BoardError(message)


class Board:
    def __init__(self, port):
        self.port = port
        self.identity = None

    def command(self, cmd):
        import serial

        with serial.Serial(port=None, baudrate=115200, timeout=0.25) as uart:
            uart.dtr = uart.rts = False
            uart.port = self.port
            uart.open()
            uart.reset_input_buffer()
            uart.write((cmd + "\n").encode())
            for _ in range(24):
                line = uart.readline(512).decode(errors="ignore")
                if re.search(r"id=\d+ ok=[01] state=", line):
                    reply = dict(re.findall(r"(\w+)=([\w.-]+)", line))
                    require(reply["ok"] == "1", f"Firmware rejected {cmd}")
                    return reply
        raise BoardError("No console reply")

    @contextmanager
    def loader(self):
        import esptool

        with redirect_stdout(io.StringIO()), esptool.detect_chip(self.port) as rom:
            esp = rom
            try:
                esp = esptool.run_stub(rom)
                esptool.attach_flash(esp)
                require(esptool.detect_flash_size(esp) == "4MB", "Expected 4 MiB")
                check_table(
                    ROOT / "partitions_dual.csv",
                    esptool.read_flash(esp, 0x8000, 0xC00, no_progress=True),
                )
                fingerprint = hashlib.sha256(bytes(esp.read_mac())).hexdigest()
                require(self.identity in (None, fingerprint), "Board changed")
                self.identity = fingerprint
                self.esp = esp
                yield
            finally:
                esptool.reset_chip(esp)
                time.sleep(2)

    def read(self):
        import esptool

        return {
            k: esptool.read_flash(self.esp, v, 4096, no_progress=True)
            for k, v in OFFSETS.items()
        }

    def write(self, changes):
        import esptool

        esptool.write_flash(
            self.esp, [(OFFSETS[k], data) for k, data in changes.items()]
        )


def stopped(board):
    s = board.command("status")
    require(s["active"] == "0" and s["stopped"] == "1", "Stop not persisted")
    return s


def inspect(board, restoring=()):
    status = board.command("status")
    require(
        all(k in status for k in ("version", "active", "stopped", "apple", "google")),
        "Unknown firmware",
    )
    with board.loader():
        before = board.read()
    for k in OFFSETS:
        require(len(before[k]) == 4096, "Short read")
        if k not in restoring:
            require(slot(k, before[k]) == status[k], "Firmware and flash disagree")
    print(
        "4 MiB, partition table verified.",
        *(
            f"{k}=" + {"0": "EMPTY", "1": "VALID"}.get(status[k], "INVALID")
            for k in OFFSETS
        ),
    )
    return before


def backup(identity, before):
    root = Path("output")
    private_directory(root, reuse=root.exists())
    folder = root / ("backup-" + secrets.token_hex(8))
    private_directory(folder)
    for k, data in before.items():
        exclusive(folder / f"{k}.bin", data)
    exclusive(folder / "board", identity.encode())
    exclusive(folder / "READY", b"")
    return folder


def program(board, before, changes, resume):
    require(bool(changes) and changes.keys() <= OFFSETS.keys(), "Invalid selection")
    expected = before | changes
    states = {k: slot(k, expected[k]) for k in OFFSETS}
    board.command("stop")
    stopped(board)
    # Verify the persisted latch across a reboot before touching either slot.
    with board.loader():
        require(board.read() == before, "Flash changed")
    stopped(board)
    path = backup(board.identity, before)
    print("Backup:", path, flush=True)
    with board.loader():
        require(board.read() == before, "Flash changed")
        changed = {k: v for k, v in changes.items() if before[k] != v}
        if changed:
            board.write(changed)
        require(board.read() == expected, "Readback mismatch")
    stopped(board)
    board.command("validate")
    status = stopped(board)
    require(
        all(status[k] == v for k, v in states.items()), "Firmware validation mismatch"
    )
    print(
        "Readback and firmware validation passed. Changed:", ",".join(changed) or "none"
    )
    if resume:
        try:
            board.command("resume")
            status = board.command("status")
            require(
                status["state"] == "ACTIVE"
                and status["stopped"] == "0"
                and status["active"] in ("1", "2"),
                "Resume failed",
            )
        except BaseException:
            board.command("stop")
            raise
        print("Firmware ACTIVE. RF and network reports not checked.")


def main():
    from serial.tools.list_ports import comports

    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--list", action="store_true")
    action.add_argument("--inspect", action="store_true")
    action.add_argument("--bundle", type=Path)
    action.add_argument("--restore", type=Path)
    parser.add_argument("--port")
    parser.add_argument("--mode", choices=("apple", "google", "both"))
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    ports = {p.device: p.description for p in comports()}
    if args.list:
        for port, description in ports.items():
            print(port, description)
        return
    if args.port not in ports:
        parser.error("Select a connected port with --port (see --list)")
    board = Board(args.port)
    if args.inspect:
        if args.resume or args.mode:
            parser.error("Inspection is read-only")
        inspect(board)
        return
    if not args.mode:
        parser.error("Select --mode")
    changes = load(args.bundle or args.restore, args.mode, bool(args.restore))
    before = inspect(board, changes if args.restore else ())
    if args.restore:
        require((args.restore / "board").read_text() == board.identity, "Wrong backup")
    print(args.port, "selected slots:", ",".join(changes), "resume:", args.resume)
    if input("Stop, back up and apply? Type FLASH: ") != "FLASH":
        sys.exit("Cancelled")
    program(board, before, changes, args.resume)


if __name__ == "__main__":
    try:
        main()
    except (Exception, KeyboardInterrupt) as error:
        if isinstance(error, BoardError):
            print(str(error), file=sys.stderr)
        sys.exit(
            "Incomplete. Check input, board and stop state. If writing started, restore selected slots from the printed backup."
        )
