"""Container-local checks with temporary credentials and mocked account requests."""

import base64
import json
import os
from pathlib import Path
import tempfile
import time
import unittest
from unittest.mock import patch

import service
import worker


class ProviderTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(folder.name)
        Path("data").mkdir()
        self.path = Path(folder.name) / "google_secrets.json"
        env = patch.dict(os.environ, GOOGLE_SECRETS_FILE=str(self.path))
        env.start()
        self.addCleanup(env.stop)

    def test_deadline_and_next_request(self):
        self.assertEqual(
            service.execute("locate", "id", timeout=0)["status"], "timeout"
        )
        self.assertEqual(
            service.execute("locate", "id")["status"], "missing_credentials"
        )

    @unittest.skipUnless(service.PROVIDER == "apple", "Apple only")
    def test_apple(self):
        import mh_endpoint

        Path("data/auth_adi.json").write_text(
            '{"dsid":"test","searchPartyToken":"test"}'
        )
        self.assertEqual(worker.credentials("apple"), "setup_required")
        Path("data/CoreADI.x86_64").touch()
        now = int(time.time())
        payload = base64.b64encode(
            (now - 978307200).to_bytes(4, "big") + b"test"
        ).decode()
        with (
            patch.object(mh_endpoint, "getAuth", return_value=("test", "test")),
            patch.object(mh_endpoint, "generate_headers", return_value={}),
            patch.object(worker.requests, "post") as post,
        ):
            response = post.return_value
            response.json.return_value = {
                "results": [
                    {"id": "other", "payload": payload},
                    {"id": "board", "payload": payload},
                ]
            }
            result = worker.run("apple", "locate", "board")
            self.assertEqual(
                result["reports"],
                [{"id": "board", "payload": payload, "timestamp": now}],
            )
            response.status_code = 401
            self.assertEqual(
                worker.run("apple", "locate", "board")["status"], "reauth_required"
            )

    @unittest.skipUnless(service.PROVIDER == "google", "Google only")
    def test_google(self):
        from Auth import token_cache

        fixture = {
            "username": "test",
            "owner_key": "aa" * 32,
            "aas_token": "mock",
            "fcm_credentials": {
                "gcm": {"android_id": 1, "app_id": "mock", "security_token": 1},
                "fcm": {"registration": {"token": "mock"}},
                "keys": {"private": "mock", "secret": "mock"},
            },
        }
        worker.install_google(self.path, json.dumps(fixture))
        with self.assertRaises(ValueError):
            worker.install_google(self.path, "{}")
        self.assertEqual(worker.credentials("google"), "configured")
        with patch.object(token_cache, "SECRETS_FILE", str(self.path)):
            token_cache.set_cached_value("test", "updated")
            self.assertEqual(json.loads(self.path.read_bytes())["test"], "updated")
        from NovaApi.ExecuteAction.LocateTracker import decrypt_locations as decrypt
        from ProtoDecoders.DeviceUpdate_pb2 import DeviceUpdate, Location

        update = DeviceUpdate()
        recent = update.deviceMetadata.information.locationInformation.reports.recentLocationAndNetworkLocations
        with (
            patch.object(decrypt, "retrieve_identity_key", return_value=b"x" * 32),
            patch.object(
                decrypt,
                "decrypt_aes_gcm",
                return_value=Location(
                    latitude=12000000, longitude=-5000000
                ).SerializeToString(),
            ),
        ):
            self.assertEqual(
                decrypt.decrypt_location_response_locations(update, structured=True), []
            )
            recent.recentLocation.geoLocation.encryptedReport.encryptedLocation = (
                b"test"
            )
            recent.recentLocation.status = 1
            recent.recentLocationTimestamp.seconds = 123
            result = decrypt.decrypt_location_response_locations(
                update, structured=True
            )[0]
            self.assertEqual(
                (result["latitude"], result["longitude"], result["timestamp"]),
                (1.2, -0.5, 123),
            )

    @unittest.skipUnless(service.PROVIDER == "google", "Google only")
    def test_refresh_scope(self):
        from ProtoDecoders.DeviceUpdate_pb2 import DevicesList
        from NovaApi.ListDevices import nbe_list_devices
        from SpotApi.UploadPrecomputedPublicKeyIds import (
            upload_precomputed_public_key_ids as upload,
        )

        devices = DevicesList()
        for name in ["other", "target"]:
            devices.deviceMetadata.add().identifierInformation.canonicIds.canonicId.add().id = name
        with (
            patch.object(
                nbe_list_devices,
                "request_device_list",
                return_value=devices.SerializeToString().hex(),
            ),
            patch.object(upload, "refresh_custom_trackers", return_value=True) as send,
        ):
            self.assertEqual(worker.refresh("missing")["status"], "not_registered")
            send.assert_not_called()
            self.assertEqual(worker.refresh("target")["status"], "ok")
            selected = send.call_args.args[0].deviceMetadata
            self.assertEqual(len(selected), 1)
            self.assertEqual(selected[0], devices.deviceMetadata[1])


if __name__ == "__main__":
    unittest.main()
