import argparse
import json
import secrets
import sys
from pathlib import Path
from typing import NoReturn

from .export import exclusive, generate
from .formats import FORMATS, convert, parse
from .validation import SIZES, validate


class Parser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        self.exit(2, "invalid arguments\n")


def main(argv: list[str] | None = None) -> int:
    parser = Parser(prog="dual-findmy")
    commands = parser.add_subparsers(dest="command", required=True)
    gen = commands.add_parser("generate")
    gen.add_argument("-n", "--nkeys", type=int, default=1)
    gen.add_argument("-p", "--prefix", default=secrets.token_hex(6))
    gen.add_argument("-v", "--verbose", action="store_true")
    gen.add_argument("-y", "--yaml")
    gen.add_argument("--export-private", action="store_true")
    gen.add_argument("-tinfs", "--thisisnotforstalking", help=argparse.SUPPRESS)
    for name in ("inspect", "convert", "validate"):
        sub = commands.add_parser(name)
        sub.add_argument("--input", type=Path, required=True)
        if name == "validate":
            sub.add_argument("--kind", choices=list(SIZES), required=True)
            sub.add_argument("--json", action="store_true")
        else:
            sub.add_argument(
                "--format",
                choices=FORMATS
                + (("apple-dfmk", "google-dfmk") if name == "inspect" else ()),
                required=True,
            )
        if name == "convert":
            sub.add_argument("--index", type=int)
            sub.add_argument("--output", type=Path, required=True)
    args = parser.parse_args(argv)
    machine = args.command == "validate" and args.json
    try:
        if args.command != "generate":
            with args.input.open("rb") as source:
                data = source.read(1402)
            if args.command == "validate" or args.format.endswith("-dfmk"):
                kind = (
                    args.kind
                    if args.command == "validate"
                    else args.format.split("-")[0]
                )
                state, version = validate(kind, data)
                code = 0 if state == "VALID" else 3
                result = {
                    "kind": kind,
                    "status": state,
                    "version": version,
                    "error": code,
                }
                if args.command == "inspect":
                    result.update(length=len(data), count=1 if code == 0 else 0)
                print(
                    json.dumps(result)
                    if machine
                    else " ".join(f"{k}={v}" for k, v in result.items())
                )
                return code
            if args.command == "convert":
                record = convert(args.format, data, args.index)
                exclusive(args.output, record)
                print("VALID", len(record))
            else:
                items = parse(args.format, data)
                print(
                    args.format,
                    "length",
                    len(data),
                    "count",
                    len(items),
                    "version legacy VALID",
                )
            return 0
        if not 1 <= args.nkeys <= (50 if args.thisisnotforstalking == "i_agree" else 1):
            parser.error("count")
        generate(args.prefix, args.nkeys, args.yaml, args.export_private)
        print("generated", args.nkeys)
        return 0
    except ValueError:
        print("invalid data", file=sys.stderr)
        return 3
    except OSError:
        if machine:
            print(
                json.dumps(
                    {
                        "kind": args.kind,
                        "status": "READ_ERROR",
                        "version": None,
                        "error": 4,
                    }
                )
            )
        print("output conflict or I/O failure", file=sys.stderr)
        return 4
    except Exception:  # noqa: BLE001 - CLI boundary must redact backend errors
        print("operation failed", file=sys.stderr)
        return 5
