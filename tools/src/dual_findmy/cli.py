import argparse
import secrets
import sys
from typing import NoReturn

from .export import generate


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
    args = parser.parse_args(argv)
    try:
        if not 1 <= args.nkeys <= (50 if args.thisisnotforstalking == "i_agree" else 1):
            parser.error("count")
        generate(args.prefix, args.nkeys, args.yaml, args.export_private)
        print("generated", args.nkeys)
        return 0
    except ValueError:
        print("invalid data", file=sys.stderr)
        return 3
    except OSError:
        print("output conflict or I/O failure", file=sys.stderr)
        return 4
    except Exception:  # noqa: BLE001 - CLI boundary must redact backend errors
        print("operation failed", file=sys.stderr)
        return 5
