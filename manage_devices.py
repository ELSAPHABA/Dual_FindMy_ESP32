"""Inventory commands for the local output directory. Sync is explicit."""

import argparse
import base64
from getpass import getpass
import hashlib
from http.client import HTTPSConnection
import json
from pathlib import Path
import re
import ssl
import sys
from urllib.parse import urlsplit
from uuid import UUID

from tools import inventory as inv
from tools.src.dual_findmy.export import check_name, exclusive, private_directory
from tools.src.dual_findmy.formats import convert


def legacy(name, apple, google, google_id=None):
    check_name(name)
    records = {}
    item = {"name": name}
    if apple:
        if not (apple / "COMPLETE").is_file():
            raise inv.Conflict("Incomplete Apple export")
        raw = (apple / "device" / f"{apple.name}_keyfile").read_bytes()
        records["apple"] = convert("apple-counted", raw, None)
        item["apple_id"] = base64.b64encode(hashlib.sha256(raw[1:]).digest()).decode()
    if google:
        matches = re.findall(
            r"(?m)^[ |\t]*([a-fA-F0-9]{40})[ |\t]*$",
            google.read_text(encoding="utf-8-sig"),
        )
        if len(matches) != 1:
            raise inv.Conflict("Expected a single Google advertisement value")
        records["google"] = convert("google-raw", bytes.fromhex(matches[0]), None)
        item["google_id"] = str(UUID(google_id))
    if not records:
        raise inv.Conflict("Specify --apple or --google")
    dest = Path("output") / name
    with inv.inventory() as db:
        for kind, data in records.items():
            inv.remember(
                db,
                kind,
                data,
                name,
                apple if kind == "apple" else google,
                item[kind + "_id"],
            )
        private_directory(dest)
        private_directory(dest / "device")
        for kind, data in records.items():
            exclusive(dest / "device" / f"{kind}.dfmk", data)
        exclusive(dest / "device.json", json.dumps(item).encode())
        exclusive(dest / "READY", b"")
    print("Imported:", dest, "(keep the original private files)")


class Endpoint:
    def __init__(self, url, ca):
        parts = urlsplit(url)
        if (
            parts.scheme != "https"
            or not parts.hostname
            or parts.username is not None
            or parts.path not in ("", "/")
            or parts.query
            or parts.fragment
        ):
            raise inv.Conflict("Use an HTTPS origin without credentials")
        self.url = "https://" + parts.netloc.lower()
        self.context = ssl.create_default_context(cafile=str(ca) if ca else None)
        self.token = None

    def request(self, method, path, data=None):
        connection = HTTPSConnection(
            urlsplit(self.url).netloc, timeout=10, context=self.context
        )
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = "Bearer " + self.token
        try:
            connection.request(
                method,
                "/api/v1/" + path,
                json.dumps(data).encode() if data else None,
                headers,
            )
            response = connection.getresponse()
            if response.status not in (200, 201, 204):
                raise inv.Conflict(f"Server rejected request (HTTP {response.status})")
            if response.status != 204:
                return json.loads(response.read())
        finally:
            connection.close()


def sync(db, endpoint, user, name):
    db.execute("BEGIN IMMEDIATE")
    board = db.execute("SELECT * FROM boards WHERE name=?", (name,)).fetchone()
    data = inv.payload(db, board)
    index = (board["chip"], endpoint.url, user)
    link = db.execute(
        "SELECT * FROM links WHERE chip=? AND url=? AND username=?", index
    ).fetchone()

    def snapshot(row):
        return hashlib.sha256(
            json.dumps({k: row.get(k) for k in data}, sort_keys=True).encode()
        ).hexdigest()

    if link:
        path = "devices/" + str(UUID(link["remote"]))
        remote = endpoint.request("GET", path)
        if snapshot(remote) != snapshot(data):
            if snapshot(remote) != link["snapshot"]:
                raise inv.Conflict("Remote record changed. Review it before syncing.")
            remote = endpoint.request("PATCH", path, data)
    else:
        rows = endpoint.request("GET", "devices")
        matches = [
            r
            for r in rows
            if any(data[k] and data[k] == r.get(k) for k in ("apple_id", "google_id"))
        ]
        if matches:
            if len(matches) != 1 or snapshot(matches[0]) != snapshot(data):
                raise inv.Conflict("Remote identifier conflict. No device changed.")
            remote = matches[0]
        else:
            remote = endpoint.request("POST", "devices", data)
    if snapshot(remote) != snapshot(data):
        raise inv.Conflict("Server response differs from local data")
    db.execute(
        """INSERT INTO links VALUES(?,?,?,?,?)
                 ON CONFLICT(chip,url,username) DO UPDATE SET snapshot=excluded.snapshot""",
        (*index, str(UUID(remote["id"])), snapshot(data)),
    )


def show(db, mode, paths=False):
    if mode == "history":
        rows = db.execute("""SELECT h.*,b.name FROM history h JOIN boards b USING(chip)
                            ORDER BY h.id DESC""")
        for r in rows:
            print(
                r["created"],
                "UTC",
                r["name"],
                r["operation"],
                r["result"],
                r["backup"] or "-",
            )
    elif mode == "keys":
        for r in db.execute("""SELECT k.*, b.name, b.state,
                            EXISTS(SELECT 1 FROM history WHERE result IN ('PENDING','FAILED')
                                   AND k.digest IN (apple,google)) AS held
                            FROM keys k LEFT JOIN boards b ON k.digest IN (b.apple,b.google)
                            ORDER BY k.label,k.kind"""):
            state = "HELD" if r["held"] else r["state"] or "UNUSED"
            print(
                r["label"],
                r["kind"],
                state,
                r["name"] or "-",
                "linked" if r["lookup"] else "missing ID",
                *([r["source"] or "board only"] if paths else []),
            )
    else:
        for r in db.execute("SELECT * FROM boards ORDER BY name"):
            print(
                r["name"],
                r["chip"][:12],
                r["state"],
                *(f"{k}={'SET' if r[k] else 'EMPTY'}" for k in ("apple", "google")),
            )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("keys").add_argument("--paths", action="store_true")
    for name in ("boards", "history"):
        commands.add_parser(name)
    cmd = commands.add_parser("import")
    cmd.add_argument("folder", type=Path)
    cmd = commands.add_parser("import-legacy")
    cmd.add_argument("name")
    cmd.add_argument("--apple", type=Path)
    cmd.add_argument("--google", type=Path)
    cmd = commands.add_parser("sync")
    cmd.add_argument("name")
    cmd.add_argument("--url", default="https://127.0.0.1:18443")
    cmd.add_argument("--ca", type=Path)
    cmd.add_argument("--user", default="operator")
    args = parser.parse_args()
    if args.command == "import-legacy":
        ident = (
            getpass("Google registered device UUID (hidden): ").strip()
            if args.google
            else None
        )
        legacy(args.name, args.apple, args.google, ident)
    elif args.command == "sync":
        ca = args.ca
        if not ca and args.url == "https://127.0.0.1:18443":
            ca = Path(__file__).resolve().parent / "server/tls/cert.pem"
        endpoint = Endpoint(args.url, ca)
        endpoint.token = endpoint.request(
            "POST", "login", {"username": args.user, "password": getpass("Password: ")}
        )["access_token"]
        try:
            with inv.inventory() as db:
                sync(db, endpoint, args.user, args.name)
            print("Synced", args.name)
        finally:
            endpoint.request("POST", "logout")
    else:
        with inv.inventory() as db:
            if args.command == "import":
                inv.index_bundle(db, args.folder)
                print("Indexed", args.folder)
            else:
                show(db, args.command, getattr(args, "paths", False))


if __name__ == "__main__":
    try:
        main()
    except inv.Conflict as error:
        sys.exit(str(error))
    except (Exception, KeyboardInterrupt):
        sys.exit(
            "Could not complete the operation. Check the input, inventory and server."
        )
