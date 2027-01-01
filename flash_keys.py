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
from tools import inventory as inv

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
        self.model = "?"
        self.capacity = "?"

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
    def loader(self, probe=False):
        import esptool

        with (
            redirect_stdout(io.StringIO()),
            esptool.detect_chip(self.port, connect_attempts=2 if probe else 7) as rom,
        ):
            esp = rom
            try:
                self.model = rom.CHIP_NAME
                require(
                    self.model in ("ESP32", "ESP32-C3", "ESP32-C6", "ESP32-H2"),
                    "UNSUPPORTED",
                )
                esp = esptool.run_stub(rom)
                esptool.attach_flash(esp)
                self.capacity = esptool.detect_flash_size(esp)
                require(self.capacity == "4MB", "UNSUPPORTED")
                fingerprint = hashlib.sha256(bytes(esp.read_mac())).hexdigest()
                require(self.identity in (None, fingerprint), "Board changed")
                self.identity = fingerprint
                table = esptool.read_flash(esp, 0x8000, 0xC00, no_progress=True)
                if (
                    probe
                    and table == b"\xff" * 0xC00
                    and all(
                        esptool.read_flash(esp, offset, 4096, no_progress=True) == EMPTY
                        for offset in (
                            esp.BOOTLOADER_FLASH_OFFSET,
                            0x20000,
                            0x120000,
                            *OFFSETS.values(),
                        )
                    )
                ):
                    raise BoardError("NEW")
                try:
                    check_table(ROOT / "partitions_dual.csv", table)
                except ValueError:
                    raise BoardError("UNKNOWN_FIRMWARE") from None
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


def program(board, before, changes, resume, on_backup=None):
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
    if on_backup:
        on_backup(path)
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


def probe(board):
    try:
        with board.loader(probe=True):
            slots = board.read()
        status = board.command("status")
        if not all(
            k in status for k in ("version", "active", "stopped", "apple", "google")
        ):
            return "UNKNOWN_FIRMWARE", None
        if any(slot(k, slots[k]) != status[k] for k in OFFSETS):
            return "CORRUPTED", None
        return None, slots
    except BoardError as error:
        code = str(error)
        return (
            code
            if code in ("NEW", "UNKNOWN_FIRMWARE", "UNSUPPORTED")
            else "UNKNOWN_FIRMWARE"
        ), None
    except ValueError:
        return "CORRUPTED", None
    except Exception:
        return "UNREACHABLE", None


def scan(ports, explicit=False):
    candidates = []
    for p in ports:
        if not explicit and (p.vid, p.pid) not in {
            (0x1A86, 0x7523),
            (0x1A86, 0x55D4),
            (0x10C4, 0xEA60),
            (0x0403, 0x6001),
            (0x303A, 0x1001),
            (0x303A, 0x0002),
        }:
            continue
        board = Board(p.device)
        status, slots = probe(board)
        with inv.inventory() as db:
            row = inv.get_board(db, board.identity)
            if slots is not None:
                status = inv.classify(db, board.identity, slots)
            inv.observe(db, board.identity, status)
        name = row["name"] if row else "-"
        print(
            p.device,
            board.model,
            board.capacity,
            (board.identity or "-")[:12],
            name,
            status,
            *(
                f"{k}={'VALID' if v != EMPTY else 'EMPTY'}"
                for k, v in (slots or {}).items()
            ),
        )
        if slots is not None:
            board.scanned_slots = slots
            candidates.append(board)
    return candidates


def tracked(board, before, changes, args):
    operation = ("RESTORE" if args.restore else "FLASH") + "_" + args.mode
    with inv.inventory() as db:
        db.execute("BEGIN IMMEDIATE")
        row = inv.get_board(db, board.identity)
        if row and args.name and args.name != row["name"]:
            raise inv.Conflict("Board already registered under another name")
        if not args.restore:
            records = inv.index_bundle(db, args.bundle)
            require(all(records[k] == v for k, v in changes.items()), "Bundle changed")
            if row and inv.classify(db, board.identity, before) not in (
                "REGISTERED",
                "UNCONFIGURED",
            ):
                inv.observe(db, board.identity, "MISMATCH")
                db.commit()
                raise BoardError("Inventory mismatch. Inspect and adopt first.")
        name = row["name"] if row else (args.name or (args.bundle or args.restore).name)
        event = inv.begin(db, board.identity, name, before | changes, operation)
        db.commit()
        db.execute("BEGIN IMMEDIATE")
        require(
            db.execute("SELECT result FROM history WHERE id=?", (event,)).fetchone()[0]
            == "PENDING",
            "Inventory changed before writing",
        )

        def saved(path):
            db.execute("UPDATE history SET backup=? WHERE id=?", (path.name, event))

        try:
            program(board, before, changes, args.resume, saved)
            inv.finish(db, event)
        except BaseException:
            db.execute("UPDATE history SET result='FAILED' WHERE id=?", (event,))
            db.commit()
            raise


def main():
    from serial.tools.list_ports import comports

    parser = argparse.ArgumentParser(description=__doc__)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--list", action="store_true")
    action.add_argument(
        "--scan", action="store_true", help="Probe known USB bridges (resets devices)"
    )
    action.add_argument(
        "--adopt",
        metavar="NAME",
        help="Record the currently verified slots without flashing",
    )
    parser.add_argument("--name", help="Local name for a newly flashed board")
    action.add_argument("--inspect", action="store_true")
    action.add_argument("--bundle", type=Path)
    action.add_argument("--restore", type=Path)
    parser.add_argument("--port")
    parser.add_argument("--mode", choices=("apple", "google", "both"))
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()
    available = list(comports())
    ports = {p.device: p.description for p in available}
    if args.list:
        for port, description in ports.items():
            print(port, description)
        return
    if args.port and args.port not in ports:
        parser.error("Select a connected port with --port (see --list)")
    if args.scan or not args.port:
        candidates = scan(
            [p for p in available if not args.port or p.device == args.port],
            bool(args.port),
        )
        if args.scan:
            if not candidates:
                print("No compatible DFMK board detected.")
            return
        if len(candidates) != 1:
            parser.error("Select one compatible port explicitly with --port")
        board = candidates[0]
    else:
        board = Board(args.port)
    if args.inspect or args.adopt:
        if args.resume or args.mode:
            parser.error("Inspection is read-only")
        slots = inspect(board) if args.port else board.scanned_slots
        with inv.inventory() as db:
            status = inv.classify(db, board.identity, slots)
            print(board.port, board.model, board.identity[:12], status)
            inv.observe(db, board.identity, status)
            if args.adopt:
                if (
                    input("Record this board and both current slots? Type ADOPT: ")
                    != "ADOPT"
                ):
                    return
                event = inv.begin(db, board.identity, args.adopt, slots, "ADOPT")
                inv.finish(db, event)
                print("Adopted", args.adopt)
        return
    if not args.mode:
        parser.error("Select --mode")
    changes = load(args.bundle or args.restore, args.mode, bool(args.restore))
    before = (
        inspect(board, changes if args.restore else ())
        if args.port
        else board.scanned_slots
    )
    if args.restore:
        require((args.restore / "board").read_text() == board.identity, "Wrong backup")
    print(
        board.port,
        board.identity[:12],
        "selected slots:",
        ",".join(changes),
        "resume:",
        args.resume,
    )
    if input("Stop, back up and apply? Type FLASH: ") != "FLASH":
        sys.exit("Cancelled")
    tracked(board, before, changes, args)


if __name__ == "__main__":
    try:
        main()
    except ModuleNotFoundError as error:
        if error.name in ("serial", "esptool"):
            sys.exit(
                'Install the flash tools with python -m pip install -e "tools[flash]"'
            )
        sys.exit("Required Python dependency missing.")
    except (Exception, KeyboardInterrupt) as error:
        if isinstance(error, (BoardError, inv.Conflict)):
            print(str(error), file=sys.stderr)
        sys.exit(
            "Incomplete. Check input, board and stop state. If writing started, restore selected slots from the printed backup."
        )
