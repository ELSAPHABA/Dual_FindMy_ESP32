"""One isolated upstream operation. stdout is reserved for the adapter."""

import base64
import contextlib
import json
import logging
import os
from pathlib import Path
import sys
import tempfile
import time

import requests


def validate_google(data):
    if not isinstance(data, dict) or not all(
        isinstance(data.get(k), str) and data[k].strip()
        for k in ("username", "aas_token", "owner_key")
    ):
        raise ValueError
    if len(bytes.fromhex(data["owner_key"])) not in (16, 32):
        raise ValueError
    fcm = data["fcm_credentials"]
    if not all(
        fcm["gcm"][field] for field in ("android_id", "security_token", "app_id")
    ):
        raise ValueError
    if not fcm["fcm"]["registration"]["token"]:
        raise ValueError
    if not fcm["keys"]["private"] or not fcm["keys"]["secret"]:
        raise ValueError


def install_google(path, raw):
    data = json.loads(raw)
    validate_google(data)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w") as f:
        json.dump(data, f)
    os.replace(f.name, path)


def credentials(provider):
    try:
        if provider == "google":
            path = Path(os.environ["GOOGLE_SECRETS_FILE"])
            validate_google(json.loads(path.read_bytes()))
        else:
            data = json.loads(Path("data/auth_adi.json").read_bytes())
            if not data["dsid"] or not data["searchPartyToken"]:
                raise ValueError
            if not Path("data/CoreADI.x86_64").is_file():
                return "setup_required"
    except FileNotFoundError:
        return "missing_credentials"
    except (TypeError, KeyError, ValueError, OSError):
        return "invalid_credentials"
    return "configured"


def apple(identifier):
    import mh_endpoint

    response = requests.post(
        "https://gateway.icloud.com/acsnservice/fetch",
        auth=mh_endpoint.getAuth(),
        headers=mh_endpoint.generate_headers(),
        json={"search": [{"startDate": 1, "ids": [identifier]}]},
        timeout=(5, 20),
    )
    if response.status_code in (401, 403):
        raise PermissionError
    response.raise_for_status()
    reports = []
    for entry in response.json()["results"]:
        if entry["id"] != identifier:
            continue
        raw = base64.b64decode(entry["payload"], validate=True)
        if len(raw) < 4:
            raise ValueError
        timestamp = int.from_bytes(raw[:4], "big") + 978307200
        if timestamp > time.time() - 7 * 86400:
            reports.append(
                dict(id=identifier, payload=entry["payload"], timestamp=timestamp)
            )
    return sorted(reports, key=lambda r: r["timestamp"], reverse=True)


def refresh(identifier):
    from NovaApi.ListDevices.nbe_list_devices import request_device_list
    from ProtoDecoders.decoder import parse_device_list_protobuf
    from ProtoDecoders.DeviceUpdate_pb2 import DevicesList
    from SpotApi.UploadPrecomputedPublicKeyIds.upload_precomputed_public_key_ids import (
        refresh_custom_trackers,
    )

    devices = parse_device_list_protobuf(request_device_list())
    for device in devices.deviceMetadata:
        ids = device.identifierInformation.canonicIds.canonicId
        if ids and ids[0].id == identifier:
            selected = DevicesList()
            selected.deviceMetadata.append(device)
            if refresh_custom_trackers(selected, strict=True):
                return {"status": "ok"}
    return {"status": "not_registered"}


def issue_google(request):
    """Only called via local Docker exec. Never expose issuance through HTTP."""
    from FMDNCrypto.eid_generator import generate_eid
    from NovaApi.ExecuteAction.LocateTracker.decrypt_locations import (
        is_mcu_tracker,
        retrieve_identity_key,
    )
    from NovaApi.ListDevices.nbe_list_devices import request_device_list
    from ProtoDecoders.decoder import parse_device_list_protobuf
    from SpotApi.CreateBleDevice.create_ble_device import register_esp32

    def trackers():
        devices = parse_device_list_protobuf(request_device_list())
        return {
            d.identifierInformation.canonicIds.canonicId[0].id: d
            for d in devices.deviceMetadata
            if is_mcu_tracker(d.information.deviceRegistration)
            and d.identifierInformation.canonicIds.canonicId
        }

    items = trackers()
    action = request["action"]
    if action == "list":
        return {"items": [[k, v.userDefinedDeviceName] for k, v in items.items()]}
    if action == "existing":
        key = request["id"]
        device = items[key]
    elif action == "create":
        name = request["name"]
        if any(d.userDefinedDeviceName == name for d in items.values()):
            raise ValueError("duplicate")
        expected = register_esp32(name=name)
        matches = [
            (k, d) for k, d in trackers().items() if d.userDefinedDeviceName == name
        ]
        ((key, device),) = matches
    else:
        raise ValueError("action")
    eid = generate_eid(retrieve_identity_key(device.information.deviceRegistration), 0)
    if action == "create" and expected != eid:
        raise ValueError("registration mismatch")
    return {"google_id": key, "eid": eid.hex()}


def run(provider, operation, identifier):
    state = credentials(provider)
    if state != "configured" or operation == "status":
        return {"status": state}
    if provider == "google":
        import fcntl

        # Share the cache writer lock with the PC tool's Docker exec process.
        lock = Path(os.environ["GOOGLE_SECRETS_FILE"]).with_suffix(".lock").open("a")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return {"status": "busy"}
        if operation == "issue":
            return issue_google(json.loads(identifier))
    try:
        if provider == "apple":
            reports = apple(identifier)
        elif operation == "refresh":
            return refresh(identifier)
        else:
            from NovaApi.ExecuteAction.LocateTracker.location_request import (
                get_location_data_for_device,
            )

            reports = get_location_data_for_device(
                identifier, "tracker", timeout=20, structured=True
            )
    except PermissionError:
        return {"status": "reauth_required"}
    except (TimeoutError, requests.Timeout):
        return {"status": "timeout"}
    except ValueError:
        return {
            "status": "decrypt_failed" if provider == "google" else "invalid_response"
        }
    return {"status": "ok" if reports else "no_reports", "reports": reports}


if __name__ == "__main__":
    os.umask(0o077)
    logging.disable(logging.CRITICAL)
    if sys.argv[1:] == ["apple-login"] and os.environ["PROVIDER"] == "apple":
        import subprocess
        from register import macos_findmy

        if not sys.stdin.isatty():
            sys.exit("Interactive terminal required")
        subprocess.run(["bash", "install_coreadi"], check=True)
        macos_findmy.get_auth(regenerate=True)
        print("Apple registration complete")
    elif sys.argv[1:] == ["install"]:
        try:
            install_google(
                Path(os.environ["GOOGLE_SECRETS_FILE"]), sys.stdin.buffer.read()
            )
        except (TypeError, KeyError, ValueError, OSError):
            sys.exit("Invalid credentials or volume. No replacement made.")
    elif sys.argv[1:] == ["issue"] and sys.stdout.isatty():
        sys.exit("Use issue_keys.py")
    else:
        with contextlib.redirect_stdout(sys.stderr):
            try:
                result = run(os.environ["PROVIDER"], sys.argv[1], sys.stdin.read())
            except (Exception, SystemExit):
                result = {"status": "unavailable"}
        print(json.dumps(result, allow_nan=False))
