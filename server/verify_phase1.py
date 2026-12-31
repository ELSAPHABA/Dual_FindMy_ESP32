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
            env={
                **os.environ,
                "FINDMY_BIND": "127.0.0.1",
                "FINDMY_PORT": "0",
                "FINDMY_OPERATOR": "alice",
            },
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
        response = urlopen(req, context=TLS, timeout=42)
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
    lookup = path + "/locations"
    api("GET", lookup, 401)
    api("GET", lookup, 404, b)
    api("GET", lookup + "?days=8", 422, a)
    api("GET", lookup + "?days=0", 200, a)
    other = api("POST", "devices", 201, b, board)
    api("GET", "devices/" + other["id"] + "/locations", 403, b)
    api("DELETE", "devices/" + other["id"], 204, b)
    result = api("GET", lookup, 200, a)
    assert (
        result["apple"]["status"] == result["google"]["status"] == "missing_credentials"
    )
    compose(
        "exec",
        "-T",
        "findmy-google",
        "python",
        "-c",
        "open('/data/google_secrets.json','w').write('{')",
    )
    assert api("GET", lookup, 200, a)["google"]["status"] == "invalid_credentials"
    compose("stop", "findmy-apple")
    partial = api("GET", lookup, 200, a)
    assert partial["apple"]["status"] == "unavailable"
    assert partial["google"]["status"] == "invalid_credentials"
    compose(
        "exec",
        "-T",
        "findmy-api",
        "python",
        "-c",
        """
import asyncio, httpx
from unittest.mock import patch
from app import locations
from uuid import uuid4
async def exercise():
    both = asyncio.Event()
    async def post(client, url, content):
        if 'apple' in url:
            await asyncio.wait_for(both.wait(), 2)
            raise httpx.ReadTimeout('simulated timeout')
        both.set()
        return httpx.Response(200, request=httpx.Request('POST',url),
                              json={'status':'ok','reports':[{'timestamp':123}]})
    with patch('app.device', return_value={'apple_id':'a','google_id':'g'}), patch.object(httpx.AsyncClient,'post',post):
        result = await locations(uuid4(),{'owner':'alice'})
        assert result['apple']['status']=='timeout'
        assert result['google']['reports']==[{'timestamp':123}]
        latest = await locations(uuid4(), {'owner':'alice'}, days=0)
        assert latest['google']['reports']==[{'timestamp':123}]
        recent = await locations(uuid4(), {'owner':'alice'}, days=1)
        assert recent['google']=={'reports':[], 'status':'no_reports'}
        assert recent['apple']['status']=='timeout'
asyncio.run(exercise())
""",
    )
    compose(
        "exec",
        "-T",
        "findmy-api",
        "python",
        "-c",
        """
from app import connect, next_device, record_refresh
with connect() as db:
    db.execute('DELETE FROM eid_refresh')
row = next_device()
assert row['google_id'] == 'test-google'
record_refresh(row, 'timeout')
assert next_device() is None
with connect() as db:
    db.execute("UPDATE eid_refresh SET next_attempt=now()")
assert next_device() == row
record_refresh(row, 'ok')
assert next_device() is None
with connect() as db:
    assert db.execute("SELECT last_success IS NOT NULL AND next_attempt > now()+interval '23 hours' AS ok FROM eid_refresh").fetchone()['ok']
""",
    )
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
    result = api("GET", lookup, 200, a)
    assert result["apple"]["status"] == "not_linked"
    assert result["google"]["status"] == "invalid_credentials"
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
        "UPDATE sessions SET expires=now() WHERE owner='bob'; DELETE FROM attempts",
    )
    api("GET", "devices", 401, b)
    for _ in range(10):
        api("POST", "login", 401, data=bad)
    api("POST", "login", 429, data=bad)
    print(
        "PASS: HTTPS, login limits, sessions, ownership, CRUD, persistence, partial results, EID retries"
    )


if __name__ == "__main__":
    try:
        test_stack()
    finally:
        compose("down", "-v")
