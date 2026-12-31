"""Local inventory. Raw slots, private keys and account secrets never enter SQLite."""

import base64
import hashlib
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from tools.src.dual_findmy.export import check_name, private_directory
from tools.src.dual_findmy.validation import SIZES, validate


class Conflict(Exception):
    """Safe to display to the operator."""


@contextmanager
def inventory():
    root = Path("output")
    directory = root / ".inventory"
    for folder in (root, directory):
        private_directory(folder, reuse=folder.exists())
    path = directory / "devices.sqlite3"
    if path.is_symlink():
        raise Conflict("Invalid inventory path")
    if not path.exists():
        os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
    db = sqlite3.connect(path, timeout=5)
    db.row_factory = sqlite3.Row
    try:
        db.executescript("""
            CREATE TABLE IF NOT EXISTS keys (
                digest TEXT PRIMARY KEY, kind TEXT NOT NULL, label TEXT NOT NULL,
                source TEXT, lookup TEXT, UNIQUE(kind,lookup)
            );
            CREATE TABLE IF NOT EXISTS boards (
                chip TEXT PRIMARY KEY, name TEXT UNIQUE NOT NULL,
                apple TEXT UNIQUE, google TEXT UNIQUE, state TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS history (
                id INTEGER PRIMARY KEY, created TEXT DEFAULT CURRENT_TIMESTAMP,
                chip TEXT NOT NULL, operation TEXT NOT NULL, result TEXT NOT NULL,
                apple TEXT, google TEXT, backup TEXT
            );
            CREATE TABLE IF NOT EXISTS links (
                chip TEXT, url TEXT, username TEXT, remote TEXT, snapshot TEXT,
                PRIMARY KEY(chip,url,username), UNIQUE(url,username,remote)
            );
        """)
        with db:
            yield db
    finally:
        db.close()


def digest(kind, data):
    if data == b"\xff" * 4096:
        return None
    n = SIZES[kind] + 12
    if (
        len(data) not in (n, 4096)
        or data[n:] != b"\xff" * (len(data) - n)
        or validate(kind, data[:n])[0] != "VALID"
    ):
        raise ValueError("Invalid DFMK")
    return hashlib.sha256(data[:n]).hexdigest()


def fingerprints(slots):
    return tuple(digest(k, slots[k]) for k in SIZES)


def remember(db, kind, data, label, source=None, lookup=None):
    check_name(label)
    key = digest(kind, data)
    if key is None:
        return
    if kind == "apple":
        expected = base64.b64encode(hashlib.sha256(data[:28]).digest()).decode()
        if lookup is not None and expected != lookup:
            raise Conflict("Apple lookup ID does not match the record")
        lookup = expected
    if lookup is not None and (
        not isinstance(lookup, str)
        or not lookup.isprintable()
        or lookup.strip() != lookup
        or not 1 <= len(lookup) <= 128
    ):
        raise Conflict("Invalid lookup ID")
    saved = db.execute("SELECT lookup FROM keys WHERE digest=?", (key,)).fetchone()
    if saved and saved[0] and lookup and saved[0] != lookup:
        raise Conflict("Record already has a different lookup ID")
    try:
        db.execute(
            """INSERT INTO keys VALUES(?,?,?,?,?)
            ON CONFLICT(digest) DO UPDATE SET
            label=CASE WHEN keys.source IS NULL THEN excluded.label ELSE keys.label END,
            source=COALESCE(keys.source,excluded.source),
            lookup=COALESCE(keys.lookup,excluded.lookup)""",
            (key, kind, label, str(source.resolve()) if source else None, lookup),
        )
    except sqlite3.IntegrityError:
        raise Conflict("Lookup ID already belongs to another key") from None


def index_bundle(db, folder):
    if not (folder / "READY").is_file():
        raise Conflict("Incomplete bundle")
    item = json.loads((folder / "device.json").read_bytes())
    records = {}
    for kind in SIZES:
        path = folder / "device" / f"{kind}.dfmk"
        lookup = item.get(kind + "_id")
        if path.exists() or lookup is not None:
            data = path.read_bytes()
            if not lookup or validate(kind, data)[0] != "VALID":
                raise Conflict("Invalid bundle")
            remember(db, kind, data, item["name"], path, lookup)
            records[kind] = data.ljust(4096, b"\xff")
    if not records:
        raise Conflict("Empty bundle")
    return records


def get_board(db, chip):
    return db.execute("SELECT * FROM boards WHERE chip=?", (chip,)).fetchone()


def reserved(db, chip, pair):
    return db.execute(
        """SELECT 1 FROM history WHERE chip<>? AND result IN ('PENDING','FAILED')
                       AND (apple=? OR google=?) UNION ALL
                       SELECT 1 FROM boards WHERE chip<>? AND (apple=? OR google=?)""",
        (chip, *pair, chip, *pair),
    ).fetchone()


def classify(db, chip, slots):
    try:
        pair = fingerprints(slots)
    except ValueError:
        return "CORRUPTED"
    if reserved(db, chip, pair):
        return "DUPLICATE"
    row = get_board(db, chip)
    if row and (row["apple"], row["google"]) != pair:
        return "MISMATCH"
    if not any(pair):
        return "UNCONFIGURED"
    if not row:
        return "UNREGISTERED"
    return "REGISTERED" if row["state"] == "VERIFIED" else "RECHECK"


def observe(db, chip, status):
    if status in ("DUPLICATE", "MISMATCH", "CORRUPTED", "UNKNOWN_FIRMWARE", "NEW"):
        db.execute("UPDATE boards SET state='RECHECK' WHERE chip=?", (chip,))


def begin(db, chip, name, slots, operation):
    check_name(name)
    pair = fingerprints(slots)
    if not db.in_transaction:
        db.execute("BEGIN IMMEDIATE")
    if reserved(db, chip, pair):
        raise Conflict("Key already assigned or reserved on another board")
    current = get_board(db, chip)
    if current and current["name"] != name:
        raise Conflict("Board already registered under another name")
    if not current:
        try:
            db.execute(
                "INSERT INTO boards(chip,name,state) VALUES(?,?,'RECHECK')",
                (chip, name),
            )
        except sqlite3.IntegrityError:
            raise Conflict("Device name already in use") from None
    db.execute("UPDATE boards SET state='RECHECK' WHERE chip=?", (chip,))
    for kind, data in slots.items():
        remember(db, kind, data, name)
    return db.execute(
        """INSERT INTO history(chip,operation,result,apple,google)
                      VALUES(?,?,'PENDING',?,?)""",
        (chip, operation, *pair),
    ).lastrowid


def finish(db, event):
    row = db.execute(
        "SELECT * FROM history WHERE id=? AND result='PENDING'", (event,)
    ).fetchone()
    if not row:
        raise Conflict("Invalid inventory transaction")
    db.execute(
        """UPDATE boards SET apple=?,google=?,state='VERIFIED' WHERE chip=?""",
        (row["apple"], row["google"], row["chip"]),
    )
    db.execute(
        """UPDATE history SET result=CASE WHEN id=? THEN 'VERIFIED'
               WHEN result='PENDING' THEN 'INTERRUPTED' ELSE 'FAILED_CHECKED' END
               WHERE chip=? AND result IN ('PENDING','FAILED')""",
        (event, row["chip"]),
    )


def payload(db, board):
    if (
        not board
        or board["state"] != "VERIFIED"
        or not (board["apple"] or board["google"])
    ):
        raise Conflict("Adopt a verified, configured board first")
    data = {"name": board["name"]}
    for kind in SIZES:
        lookup = None
        if board[kind]:
            lookup = db.execute(
                "SELECT lookup FROM keys WHERE digest=?", (board[kind],)
            ).fetchone()[0]
            if not lookup:
                raise Conflict("Import the matching registration ID before sync")
        data[kind + "_id"] = lookup
    return data
