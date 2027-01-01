"""Private Compose endpoint. Each operation has a hard deadline and fresh FCM state."""

import json
import os
import signal
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from worker import credentials

PROVIDER = os.environ["PROVIDER"]
LOCK = threading.Lock()


def execute(operation, identifier, timeout=32):
    if not LOCK.acquire(blocking=False):
        return {"status": "busy"}
    try:
        with subprocess.Popen(
            [sys.executable, str(Path(__file__).with_name("worker.py")), operation],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        ) as child:
            try:
                output, _ = child.communicate(identifier.encode(), timeout=timeout)
            except subprocess.TimeoutExpired:
                os.killpg(child.pid, signal.SIGKILL)
                child.communicate()
                return {"status": "timeout"}
            return json.loads(output)
    except (ValueError, OSError):
        return {"status": "unavailable"}
    finally:
        LOCK.release()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, result):
        data = json.dumps(result).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path != "/health":
            return self.send_error(404)
        self.reply({"status": credentials(PROVIDER)})

    def do_POST(self):
        if self.path != "/locate" and not (
            PROVIDER == "google" and self.path == "/refresh"
        ):
            return self.send_error(404)
        try:
            self.connection.settimeout(5)
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 512:
                raise ValueError
            identifier = self.rfile.read(length).decode()
            if (
                not identifier.strip()
                or len(identifier) > 128
                or not identifier.isprintable()
            ):
                raise ValueError
        except (OSError, ValueError):
            return self.send_error(400)
        state = credentials(PROVIDER)
        self.reply(
            execute(self.path[1:], identifier)
            if state == "configured"
            else {"status": state}
        )


if __name__ == "__main__":
    print(PROVIDER, credentials(PROVIDER), flush=True)
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
