"""Prepare a private device bundle. Google uses the running Compose account."""

import argparse
import base64
import hashlib
import json
from pathlib import Path
import subprocess
import sys

from tools.src.dual_findmy.export import (
    check_name,
    exclusive,
    generate,
    private_directory,
)
from tools.src.dual_findmy.formats import convert
from tools.inventory import Conflict, index_bundle, inventory

ROOT = Path(__file__).resolve().parent


class IssuanceError(Exception):
    """Messages here must never contain account data."""


def google(action, **fields):
    result = subprocess.run(
        [
            "docker",
            "compose",
            "exec",
            "-T",
            "findmy-google",
            "python",
            "/adapter/worker.py",
            "issue",
        ],
        cwd=ROOT,
        input=json.dumps(dict(action=action, **fields)).encode(),
        capture_output=True,
        timeout=90,
        check=True,
    )
    response = json.loads(result.stdout)
    if "status" in response:
        raise IssuanceError(
            "Check findmy-google, its credentials and registration state."
        )
    return response


def get_google(folder, mode):
    items = google("list")["items"]
    pending = folder / "GOOGLE_PENDING"
    if mode == "existing":
        if not items:
            raise IssuanceError("No registered MCU")
        for n, (_, label) in enumerate(items, 1):
            print(n, json.dumps(label, ensure_ascii=False))
        index = int(input("MCU number: "))
        if not 1 <= index <= len(items):
            raise ValueError
        return google("existing", id=items[index - 1][0])
    matches = [key for key, label in items if label == folder.name]
    if pending.exists():
        if len(matches) == 1:
            return google("existing", id=matches[0])
        if matches:
            raise IssuanceError(
                "Multiple matching registrations. Resolve duplicate names first."
            )
        if (
            input(
                "No matching registration yet. Check Google first. Type RECREATE only if absent: "
            )
            != "RECREATE"
        ):
            raise IssuanceError("Registration pending. No new registration submitted.")
        return google("create", name=folder.name)
    if matches:
        raise IssuanceError("Name already exists. Retry with existing registration.")
    if (
        input(f"Register {folder.name} on the Compose Google account? Type CREATE: ")
        != "CREATE"
    ):
        raise ValueError
    exclusive(pending, b"")
    return google("create", name=folder.name)


def save(path, data):
    if path.exists():
        if path.read_bytes() != data:
            raise FileExistsError
    else:
        exclusive(path, data)


def issue(name, mode, export_private=False, retry=False):
    check_name(name)
    root = Path("output")
    private_directory(root, reuse=root.exists())
    folder = root / name
    device = folder / "device"
    plan = folder / "plan.json"
    ready = folder / "READY"
    if retry:
        if not plan.is_file():
            raise IssuanceError("No plan to resume.")
        for directory in (folder, device):
            private_directory(directory, reuse=True)
        if ready.exists() or json.loads(plan.read_bytes()) != mode:
            raise FileExistsError
    else:
        if mode != "google":
            if not export_private:
                raise ValueError("Apple requires --export-private")
            generate(name, 1, None, True)
        else:
            private_directory(folder)
            private_directory(device)
        exclusive(plan, json.dumps(mode).encode())

    metadata = {"name": name}
    if mode != "google":
        private_directory(folder / "private", reuse=True)
        if not (folder / "COMPLETE").is_file():
            raise ValueError
        key = json.loads((folder / "private" / f"{name}_devices.json").read_bytes())[0]
        raw = (device / f"{name}_keyfile").read_bytes()
        record = convert("apple-counted", raw, None)
        from cryptography.hazmat.primitives.asymmetric import ec

        scalar = int.from_bytes(
            base64.b64decode(key["privateKey"], validate=True), "big"
        )
        public = ec.derive_private_key(scalar, ec.SECP224R1()).public_key()
        if public.public_numbers().x.to_bytes(28, "big") != raw[1:]:
            raise ValueError
        save(device / "apple.dfmk", record)
        metadata["apple_id"] = base64.b64encode(
            hashlib.sha256(raw[1:]).digest()
        ).decode()
    if mode != "apple":
        result = get_google(folder, google_mode(folder))
        identifier = result["google_id"]
        if not isinstance(identifier, str) or not 1 <= len(identifier.strip()) <= 128:
            raise ValueError
        save(
            device / "google.dfmk",
            convert("google-raw", bytes.fromhex(result["eid"]), None),
        )
        metadata["google_id"] = identifier
    save(folder / "device.json", json.dumps(metadata, indent=2).encode())
    exclusive(ready, b"")
    with inventory() as db:
        index_bundle(db, folder)
    print("READY:", folder)


def google_mode(folder):
    if (folder / "GOOGLE_PENDING").exists():
        return "new"
    choice = input("Google registration [existing/new]: ").strip()
    if choice not in ("existing", "new"):
        raise ValueError
    return choice


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("--mode", choices=("apple", "google", "both"), required=True)
    parser.add_argument(
        "--export-private",
        action="store_true",
        help="Consent to saving plaintext Apple private keys for the app",
    )
    parser.add_argument(
        "--retry", action="store_true", help="Continue an incomplete plan"
    )
    args = parser.parse_args()
    if not args.retry and args.mode != "google" and not args.export_private:
        parser.error("Apple requires --export-private")
    try:
        issue(args.name, args.mode, args.export_private, args.retry)
    except (IssuanceError, Conflict) as error:
        sys.exit(str(error))
    except FileExistsError:
        sys.exit(
            "Output conflict. Use a fresh name or --retry for the same incomplete plan."
        )
    except (Exception, KeyboardInterrupt):
        sys.exit(
            "Issuance incomplete. Check inputs, account and registration. Keep existing files and retry the same plan."
        )


if __name__ == "__main__":
    main()
