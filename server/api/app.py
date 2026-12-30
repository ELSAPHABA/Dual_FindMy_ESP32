import getpass
import hashlib
import secrets
import sys
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated
from uuid import UUID, uuid4

import psycopg
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from psycopg.rows import dict_row
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

hasher = PasswordHasher()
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
    yield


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
