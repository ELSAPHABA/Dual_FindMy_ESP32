"""Run against a disposable Compose project with its own Postgres volume."""

import json
import os
from pathlib import Path
import secrets
import ssl
import subprocess
from urllib.error import HTTPError
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
PROJECT = "dual-test-" + secrets.token_hex(6)
TLS = ssl.create_default_context(cafile=str(ROOT / "server/tls/cert.pem"))


def compose(*args, stdin=None):
    return (
        subprocess.check_output(
            ["docker", "compose", "-p", PROJECT, *args],
            cwd=ROOT,
            input=stdin.encode() if stdin else None,
            env={**os.environ, "FINDMY_BIND": "127.0.0.1", "FINDMY_PORT": "0"},
        )
        .decode()
        .strip()
    )


def api(method, path, expected, token=None, data=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = "Bearer " + token
    body = json.dumps(data).encode() if data is not None else None
    req = Request(
        f"https://127.0.0.1:{port}/api/v1/{path}", body, headers, method=method
    )
    try:
        response = urlopen(req, context=TLS, timeout=8)
    except HTTPError as exc:
        response = exc
    with response:
        assert response.status == expected, (method, path, response.status, expected)
        return json.loads(response.read() or b"null")


def test_stack():
    global port
    compose("up", "--build", "--wait", "-d")
    port = compose("port", "findmy-api", "8443").rsplit(":", 1)[1]
    password = secrets.token_urlsafe()
    for name in ("alice", "bob"):
        compose(
            "exec",
            "-T",
            "findmy-api",
            "python",
            "app.py",
            name,
            stdin=f"{password}\n{password}\n",
        )

    def login(name):
        return api("POST", "login", 200, data=dict(username=name, password=password))[
            "access_token"
        ]

    bad = dict(username="alice", password="incorrect-password")
    api("POST", "login", 401, data=bad)
    api("GET", "devices", 401)
    a, b = login("alice"), login("bob")
    api("POST", "devices", 422, a, {"name": "board"})
    board = dict(name="board", apple_id="test-apple", google_id="test-google")
    item = api("POST", "devices", 201, a, board)
    path = "devices/" + item["id"]
    for field in ("apple_id", "google_id"):
        api("POST", "devices", 409, a, {"name": "other", field: board[field]})
    assert api("GET", "devices", 200, b) == []
    for method in ("GET", "PATCH", "DELETE"):
        api(method, path, 404, b, {"name": "other"} if method == "PATCH" else None)
    api("PATCH", path, 422, a, dict(apple_id=None, google_id=None))
    changed = api("PATCH", path, 200, a, dict(name="new", apple_id=None))
    assert changed["apple_id"] is None and changed["google_id"] == board["google_id"]
    compose("up", "--force-recreate", "--wait", "-d")
    port = compose("port", "findmy-api", "8443").rsplit(":", 1)[1]
    assert api("GET", path, 200, a) == changed
    assert api("GET", "devices", 200, a) == [changed]
    api("DELETE", path, 204, a)
    api("GET", path, 404, a)
    api("POST", "logout", 204, a)
    api("GET", "devices", 401, a)
    compose(
        "exec",
        "-T",
        "findmy-db",
        "psql",
        "-U",
        "findmy",
        "-c",
        "UPDATE sessions SET expires=now() WHERE owner='bob'",
    )
    api("GET", "devices", 401, b)
    for _ in range(7):
        api("POST", "login", 401, data=bad)
    api("POST", "login", 429, data=bad)
    print("PASS: HTTPS, login limits, sessions, ownership, CRUD, persistence")


if __name__ == "__main__":
    try:
        test_stack()
    finally:
        compose("down", "-v")
