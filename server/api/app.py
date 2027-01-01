import asyncio
import getpass
import logging
import os
import hashlib
import secrets
import sys
import time
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

import httpx
import psycopg
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

hasher = PasswordHasher()
operator = os.environ.get("FINDMY_OPERATOR", "operator")
dummy = hasher.hash(secrets.token_hex())
schema = """
CREATE TABLE IF NOT EXISTS users (
    username text PRIMARY KEY, password_hash text NOT NULL
);
CREATE TABLE IF NOT EXISTS attempts (
    ip inet PRIMARY KEY, started timestamptz NOT NULL, count integer NOT NULL
);
CREATE TABLE IF NOT EXISTS sessions (
    digest bytea PRIMARY KEY, owner text NOT NULL REFERENCES users,
    expires timestamptz NOT NULL DEFAULT now() + interval '12 hours'
);
CREATE TABLE IF NOT EXISTS devices (
    id uuid PRIMARY KEY, owner text NOT NULL REFERENCES users,
    name text NOT NULL, apple_id text, google_id text,
    created_at timestamptz NOT NULL DEFAULT now(),
    updated_at timestamptz NOT NULL DEFAULT now(),
    CHECK (apple_id IS NOT NULL OR google_id IS NOT NULL),
    UNIQUE(owner, apple_id), UNIQUE(owner, google_id)
);
CREATE TABLE IF NOT EXISTS eid_refresh (
    device uuid PRIMARY KEY REFERENCES devices ON DELETE CASCADE,
    google_id text NOT NULL, status text NOT NULL,
    last_success timestamptz, next_attempt timestamptz NOT NULL
);
"""


def connect():
    return psycopg.connect(
        host="findmy-db",
        dbname="findmy",
        user="findmy",
        password=Path("/run/secrets/db_password").read_text().strip(),
        row_factory=dict_row,
        connect_timeout=3,
    )


@asynccontextmanager
async def lifespan(app):
    with connect() as db:
        db.execute(schema)
    scheduler = asyncio.create_task(refresh_loop())
    try:
        yield
    finally:
        scheduler.cancel()
        with suppress(asyncio.CancelledError):
            await scheduler


async def query(provider, identifier, action="locate"):
    if not identifier:
        return {"status": "not_linked"}
    try:
        async with httpx.AsyncClient(
            trust_env=False, timeout=httpx.Timeout(34, connect=3)
        ) as client:
            response = await asyncio.wait_for(
                client.post(
                    f"http://findmy-{provider}:8080/{action}",
                    content=identifier.encode(),
                ),
                timeout=35,
            )
        response.raise_for_status()
        result = response.json()
        if isinstance(result, dict) and isinstance(result.get("status"), str):
            return result
    except httpx.ConnectTimeout:
        return {"status": "unavailable"}
    except (asyncio.TimeoutError, httpx.TimeoutException):
        return {"status": "timeout"}
    except (ValueError, httpx.HTTPError):
        pass
    return {"status": "unavailable"}


def next_device():
    with connect() as db:
        return db.execute(
            """
            SELECT d.id, d.google_id FROM devices d
            LEFT JOIN eid_refresh r ON r.device=d.id AND r.google_id=d.google_id
            WHERE d.owner=%s AND d.google_id IS NOT NULL
              AND (r.next_attempt IS NULL OR r.next_attempt<=now())
            ORDER BY r.next_attempt NULLS FIRST, d.created_at LIMIT 1
            """,
            (operator,),
        ).fetchone()


def record_refresh(row, status):
    delay = {"ok": 86400, "busy": 60}.get(status, 900)
    with connect() as db:
        db.execute(
            """
            INSERT INTO eid_refresh(device, google_id, status, last_success, next_attempt)
            SELECT id,google_id,%s,CASE WHEN %s THEN now() END,
                   now()+make_interval(secs => %s)
            FROM devices WHERE id=%s AND google_id=%s
            ON CONFLICT(device) DO UPDATE SET google_id=excluded.google_id,
                status=excluded.status, next_attempt=excluded.next_attempt,
                last_success=COALESCE(excluded.last_success,
                    CASE WHEN eid_refresh.google_id=excluded.google_id THEN eid_refresh.last_success END)
            """,
            (status, status == "ok", delay, row["id"], row["google_id"]),
        )


async def refresh_loop():
    while True:
        try:
            row = await asyncio.to_thread(next_device)
            if row:
                result = await query("google", row["google_id"], "refresh")
                await asyncio.to_thread(record_refresh, row, result["status"])
                continue
        except psycopg.Error:
            logging.warning("EID scheduler database error. Retrying in 60 seconds.")
        await asyncio.sleep(60)


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
api = APIRouter(prefix="/api/v1")


@app.exception_handler(RequestValidationError)
async def invalid_input(request, exc):
    return JSONResponse({"detail": "invalid input"}, status_code=422)


@app.exception_handler(psycopg.errors.UniqueViolation)
async def duplicate(request, exc):
    return JSONResponse({"detail": "device already linked"}, status_code=409)


@app.middleware("http")
async def no_cache(request, call_next):
    response = await call_next(request)
    response.headers["Cache-Control"] = "no-store"
    return response


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(pattern=r"^[a-zA-Z0-9_.-]{1,64}$")
    password: str = Field(min_length=12, max_length=256, repr=False)


Text = Annotated[
    str,
    StringConstraints(
        strip_whitespace=True,
        min_length=1,
        max_length=128,
        pattern=r"^[^\x00-\x1f\x7f]+$",
    ),
]


class Change(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Text | None = None
    apple_id: Text | None = None
    google_id: Text | None = None


class Device(Change):
    name: Text


def digest(token):
    return hashlib.sha256(token.encode()).digest()


@app.get("/health")
def health():
    with connect() as db:
        db.execute("SELECT 1")
    return {"ok": True}


@api.post("/login")
def login(data: Credentials, request: Request):
    ip = request.client.host
    with connect() as db:
        db.execute("DELETE FROM attempts WHERE started < now() - interval '1 minute'")
        attempts = db.execute(
            """
            INSERT INTO attempts VALUES (%s, now(), 1)
            ON CONFLICT (ip) DO UPDATE SET count = attempts.count + 1
            RETURNING count""",
            (ip,),
        ).fetchone()
        user = db.execute(
            "SELECT password_hash FROM users WHERE username=%s", (data.username,)
        ).fetchone()
    if attempts["count"] > 10:
        raise HTTPException(429, "retry later")
    try:
        hasher.verify(user["password_hash"] if user else dummy, data.password)
    except VerifyMismatchError:
        raise HTTPException(401, "invalid credentials") from None
    if not user:
        raise HTTPException(401, "invalid credentials")
    token = secrets.token_urlsafe(32)
    with connect() as db:
        db.execute("DELETE FROM sessions WHERE expires <= now()")
        row = db.execute(
            "INSERT INTO sessions(digest, owner) VALUES (%s,%s) RETURNING expires",
            (digest(token), data.username),
        ).fetchone()
    return {"access_token": token, "token_type": "Bearer", "expires_at": row["expires"]}


def session(auth: HTTPAuthorizationCredentials = Depends(HTTPBearer(auto_error=False))):
    if auth:
        with connect() as db:
            row = db.execute(
                "SELECT owner,digest FROM sessions WHERE digest=%s AND expires>now()",
                (digest(auth.credentials),),
            ).fetchone()
            if row:
                return row
    raise HTTPException(401, "login required")


Session = Annotated[dict, Depends(session)]


@api.post("/logout", status_code=204)
def logout(user: Session):
    with connect() as db:
        db.execute("DELETE FROM sessions WHERE digest=%s", (user["digest"],))


@api.get("/devices")
def devices(user: Session):
    with connect() as db:
        return db.execute(
            "SELECT * FROM devices WHERE owner=%s ORDER BY created_at", (user["owner"],)
        ).fetchall()


def check_device(data):
    if not data["name"] or not (data["apple_id"] or data["google_id"]):
        raise HTTPException(422, "name and at least one provider required")


@api.post("/devices", status_code=201)
def create_device(data: Device, user: Session):
    check_device(data.model_dump())
    with connect() as db:
        return db.execute(
            """
            INSERT INTO devices(id,owner,name,apple_id,google_id)
            VALUES (%s,%s,%s,%s,%s) RETURNING *""",
            (uuid4(), user["owner"], data.name, data.apple_id, data.google_id),
        ).fetchone()


def found(row):
    if not row:
        raise HTTPException(404, "device not found")
    return row


@api.get("/devices/{device_id}")
def device(device_id: UUID, user: Session):
    with connect() as db:
        return found(
            db.execute(
                "SELECT * FROM devices WHERE id=%s AND owner=%s",
                (device_id, user["owner"]),
            ).fetchone()
        )


@api.patch("/devices/{device_id}")
def update(device_id: UUID, data: Change, user: Session):
    with connect() as db:
        row = found(
            db.execute(
                "SELECT * FROM devices WHERE id=%s AND owner=%s FOR UPDATE",
                (device_id, user["owner"]),
            ).fetchone()
        )
        row.update(data.model_dump(exclude_unset=True))
        check_device(row)
        return db.execute(
            """
            UPDATE devices SET name=%(name)s, apple_id=%(apple_id)s,
            google_id=%(google_id)s, updated_at=now()
            WHERE id=%(id)s AND owner=%(owner)s RETURNING *""",
            row,
        ).fetchone()


@api.delete("/devices/{device_id}", status_code=204)
def delete(device_id: UUID, user: Session):
    with connect() as db:
        found(
            db.execute(
                "DELETE FROM devices WHERE id=%s AND owner=%s RETURNING id",
                (device_id, user["owner"]),
            ).fetchone()
        )


@api.get("/devices/{device_id}/locations")
async def locations(device_id: UUID, user: Session, days: Annotated[int | None, Query(ge=0, le=7)] = None):
    row = await asyncio.to_thread(device, device_id, user)
    # The two mounted account volumes belong to one operator only.
    if user["owner"] != operator:
        raise HTTPException(403, "provider accounts not linked")
    apple, google = await asyncio.gather(
        query("apple", row["apple_id"]), query("google", row["google_id"])
    )
    if days is not None:
        now = int(time.time())
        for group in (apple, google):
            if group["status"] != "ok":
                continue
            reports = group.get("reports")
            if not isinstance(reports, list):
                group.update(status="invalid_response", reports=[])
                continue
            rows = [
                r for r in reports if isinstance(r, dict)
                and isinstance(r.get("timestamp"), (int, float)) and 0 < r["timestamp"] <= now
            ]
            if days:
                rows = [r for r in rows if r["timestamp"] >= now - days * 86400]
            elif rows:
                rows = [max(rows, key=lambda r: r["timestamp"])]
            group.update(reports=rows, status="ok" if rows else "no_reports")
    return {"device_id": device_id, "apple": apple, "google": google}


app.include_router(api)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python app.py USERNAME")
    password = getpass.getpass("Password (12-256 characters): ")
    if password != getpass.getpass("Confirm password: "):
        raise SystemExit("Passwords differ")
    try:
        credentials = Credentials(username=sys.argv[1], password=password)
    except ValueError:
        raise SystemExit("Invalid username or password length") from None
    with connect() as db:
        if not db.execute(
            "INSERT INTO users VALUES (%s,%s) ON CONFLICT DO NOTHING",
            (credentials.username, hasher.hash(password)),
        ).rowcount:
            raise SystemExit("Account already exists")
