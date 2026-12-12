"""Single-process LinguaFlow snapshot service. Run separately from server.py."""
import base64
import binascii
import hashlib
import os
import secrets
import sqlite3
import threading
import time
from collections import deque
from contextlib import asynccontextmanager, closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field


MAX_PAYLOAD = 4 * 1024 * 1024
SESSION_SECONDS = 7 * 86400
HASH_SLOTS = threading.BoundedSemaphore(2)

SCHEMA = """
CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    username TEXT UNIQUE NOT NULL,
    hash_salt BLOB NOT NULL,
    password_hash BLOB NOT NULL,
    data_salt TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 0,
    payload TEXT,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS sessions (
    token_hash BLOB PRIMARY KEY NOT NULL,
    account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
    expires_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_by_account ON sessions(account_id);
CREATE INDEX IF NOT EXISTS sessions_by_expiry ON sessions(expires_at);
"""


class Input(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class Password(Input):
    password: str = Field(min_length=10, max_length=128, repr=False)


class Credentials(Password):
    username: str = Field(pattern=r"^[a-zA-Z0-9_-]{3,32}$")


class Registration(Credentials):
    invite: str = Field(min_length=1, max_length=256, repr=False)


class Version(Input):
    revision: int = Field(ge=0, lt=2**53)


class Snapshot(Version):
    payload: str = Field(repr=False)


class RequestLimits:
    """Count actual bytes during JSON parsing, including chunked uploads."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        remaining = 5 * 1024 * 1024 if scope["method"] == "PUT" else 8192

        async def read():
            nonlocal remaining
            message = await receive()
            remaining -= len(message.get("body", b""))
            if remaining < 0:
                raise HTTPException(413, "请求体过大")
            return message

        async def no_cache(message):
            if message["type"] == "http.response.start":
                message["headers"].append((b"cache-control", b"no-store"))
            await send(message)

        await self.app(scope, read, no_cache)


class AttemptLimit:
    """Bound expensive authentication work in this one-process service."""

    def __init__(self):
        self.lock = threading.Lock()
        self.attempts = deque()

    def check(self, request: Request, username: str, registering=False):
        address = request.client.host if request.client else ""
        with self.lock:
            now = time.monotonic()
            while self.attempts and self.attempts[0][0] <= now - 300:
                self.attempts.popleft()
            if (
                len(self.attempts) >= 300
                or sum(peer == address for _, peer, _, _ in self.attempts) >= 30
                or sum(user == username for _, _, user, _ in self.attempts) >= 10
                or (registering and sum(reg and peer == address for _, peer, _, reg in self.attempts) >= 5)
            ):
                raise HTTPException(429, "尝试次数过多，请稍后重试", headers={"Retry-After": "300"})
            self.attempts.append((now, address, username, registering))


def password_hash(password: str, salt: bytes) -> bytes:
    with HASH_SLOTS:
        return hashlib.scrypt(
            password.encode(), salt=salt, n=2**15, r=8, p=3, dklen=32, maxmem=64 * 1024 * 1024
        )


def check_envelope(payload: str):
    """Check framing only. The service never receives the AES key."""
    if len(payload) > MAX_PAYLOAD:
        raise HTTPException(413, "加密快照不能超过 4 MiB")
    try:
        version, iv, ciphertext = payload.split(".", 2)
        if version != "LF1" or len(iv) != 16 or len(base64.b64decode(iv, validate=True)) != 12:
            raise ValueError
        data = base64.b64decode(ciphertext, validate=True)
        if len(data) <= 16 or base64.b64encode(data).decode() != ciphertext:
            raise ValueError
    except (ValueError, binascii.Error):
        raise HTTPException(422, "需要有效的 LF1 加密快照") from None


def issue_session(db, account_id, username, salt):
    now = int(time.time())
    token = secrets.token_urlsafe(32)
    db.execute("DELETE FROM sessions WHERE expires_at <= ?", (now,))
    db.execute(
        "INSERT INTO sessions(token_hash, account_id, expires_at) VALUES(?, ?, ?)",
        (hashlib.sha256(token.encode()).digest(), account_id, now + SESSION_SECONDS),
    )
    return {"username": username, "token": token, "salt": salt}


def authenticated(db, request: Request):
    scheme, _, token = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() == "bearer" and len(token) == 43:
        row = db.execute(
            """SELECT a.id, a.username, a.hash_salt, a.password_hash, s.token_hash
               FROM sessions s JOIN accounts a ON a.id = s.account_id
               WHERE s.token_hash = ? AND s.expires_at > ?""",
            (hashlib.sha256(token.encode()).digest(), int(time.time())),
        ).fetchone()
        if row:
            return row
    raise HTTPException(401, "会话无效或已过期，请重新登录", headers={"WWW-Authenticate": "Bearer"})


def create_app() -> FastAPI:
    path = Path(os.getenv("LF_SYNC_DB", "~/.local/share/linguaflow/sync.sqlite3")).expanduser()
    invite = os.getenv("LF_SYNC_INVITE", "")
    origins = os.getenv("LF_SYNC_ALLOWED_ORIGINS")
    attempts = AttemptLimit()

    @contextmanager
    def connection(*, write=False):
        # Each request gets its own connection. Acquire the write lock before
        # checking a session to serialize revocation, revision checks and writes.
        with closing(sqlite3.connect(path, timeout=5)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("PRAGMA secure_delete=ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db

    @asynccontextmanager
    async def lifespan(app):
        if len(invite) > 256:
            raise ValueError("LF_SYNC_INVITE 不能超过 256 个字符")
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        path.touch(mode=0o600, exist_ok=True)
        with connection(write=True) as db:
            db.executescript(SCHEMA)
        yield

    app = FastAPI(title="LinguaFlow Sync", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.add_middleware(RequestLimits)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["https://airzhixian-cloud.github.io"] if origins is None else [
            origin.strip() for origin in origins.split(",") if origin.strip()
        ],
        allow_origin_regex=r"https?://(localhost|127\.0\.0\.1|\[::1\])(:\d+)?" if origins is None else None,
        allow_methods=["GET", "POST", "PUT", "DELETE"],
        allow_headers=["Authorization", "Content-Type"],
        expose_headers=["Retry-After"],
    )

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, exc):
        # FastAPI's default validation detail includes the invalid input.
        return JSONResponse({"detail": "请求内容无效，请核对字段、类型及长度"}, status_code=422)

    @app.exception_handler(sqlite3.Error)
    async def storage_unavailable(request, exc):
        return JSONResponse({"detail": "同步存储暂不可用，请稍后重试"}, status_code=503)

    @app.get("/sync/health")
    def health():
        with connection() as db:
            db.execute("SELECT 1 FROM accounts LIMIT 1")
        return {"ok": True, "registration_open": bool(invite)}

    @app.post("/sync/register")
    def register(body: Registration, request: Request):
        username = body.username.lower()
        attempts.check(request, username, registering=True)
        if not invite:
            raise HTTPException(403, "服务端未开放注册")
        if not secrets.compare_digest(body.invite.encode(), invite.encode()):
            raise HTTPException(403, "邀请码无效")
        hash_salt = secrets.token_bytes(16)
        salt = secrets.token_urlsafe(32)
        verifier = password_hash(body.password, hash_salt)
        with connection(write=True) as db:
            cursor = db.execute(
                """INSERT INTO accounts(username, hash_salt, password_hash, data_salt)
                   VALUES (?, ?, ?, ?) ON CONFLICT(username) DO NOTHING""",
                (username, hash_salt, verifier, salt),
            )
            if not cursor.rowcount:
                raise HTTPException(409, "用户名已被使用")
            return issue_session(db, cursor.lastrowid, username, salt)

    @app.post("/sync/login")
    def login(body: Credentials, request: Request):
        username = body.username.lower()
        attempts.check(request, username)
        with connection() as db:
            account = db.execute(
                "SELECT id, hash_salt, password_hash, data_salt FROM accounts WHERE username = ?",
                (username,),
            ).fetchone()
        # Use the same work factor for an unknown username, outside any DB lock.
        verifier = password_hash(body.password, account["hash_salt"] if account else secrets.token_bytes(16))
        if not account or not secrets.compare_digest(account["password_hash"], verifier):
            raise HTTPException(401, "用户名或密码错误")
        with connection(write=True) as db:
            if not db.execute("SELECT 1 FROM accounts WHERE id = ?", (account["id"],)).fetchone():
                raise HTTPException(401, "用户名或密码错误")
            return issue_session(db, account["id"], username, account["data_salt"])

    @app.post("/sync/logout")
    def logout(request: Request):
        with connection(write=True) as db:
            account = authenticated(db, request)
            db.execute("DELETE FROM sessions WHERE token_hash = ?", (account["token_hash"],))
        return {"ok": True}

    @app.get("/sync/snapshot")
    def snapshot(request: Request):
        with connection() as db:
            account = authenticated(db, request)
            row = db.execute(
                "SELECT revision, payload, updated_at FROM accounts WHERE id = ?", (account["id"],)
            ).fetchone()
            return dict(row)

    def replace_snapshot(request: Request, revision: int, payload: str | None):
        with connection(write=True) as db:
            account = authenticated(db, request)
            updated_at = datetime.now(timezone.utc).isoformat(timespec="milliseconds")
            cursor = db.execute(
                """UPDATE accounts SET payload = ?, revision = revision + 1, updated_at = ?
                   WHERE id = ? AND revision = ?""",
                (payload, updated_at, account["id"], revision),
            )
            if not cursor.rowcount:
                raise HTTPException(409, "云端版本已变更，请先获取最新快照")
        return {"revision": revision + 1, "updated_at": updated_at}

    @app.put("/sync/snapshot")
    def upload(body: Snapshot, request: Request):
        check_envelope(body.payload)
        return replace_snapshot(request, body.revision, body.payload)

    @app.delete("/sync/snapshot")
    def clear(body: Version, request: Request):
        return replace_snapshot(request, body.revision, None)

    @app.delete("/sync/account")
    def delete_account(body: Password, request: Request):
        with connection() as db:
            account = authenticated(db, request)
        attempts.check(request, account["username"])
        verifier = password_hash(body.password, account["hash_salt"])
        if not secrets.compare_digest(account["password_hash"], verifier):
            raise HTTPException(403, "密码验证失败")
        with connection(write=True) as db:
            authenticated(db, request)
            db.execute("DELETE FROM accounts WHERE id = ?", (account["id"],))
        return {"ok": True}

    return app


app = create_app()
