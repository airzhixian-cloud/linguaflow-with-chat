"""Integration tests with temporary SQLite storage and concurrent ASGI requests."""
import asyncio
import base64
import os
import sqlite3
import tempfile
import unittest
from contextlib import AsyncExitStack, closing
from datetime import datetime
from pathlib import Path
from unittest.mock import patch

import httpx

import sync_server


def envelope(data: bytes) -> str:
    iv = base64.b64encode(os.urandom(12)).decode()
    ciphertext = base64.b64encode(data + os.urandom(16)).decode()
    return f"LF1.{iv}.{ciphertext}"


def bearer(session):
    return {"Authorization": "Bearer " + session["token"]}


class SyncTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.stack = AsyncExitStack()
        self.addAsyncCleanup(self.stack.aclose)
        folder = self.stack.enter_context(tempfile.TemporaryDirectory())
        self.path = Path(folder) / "private" / "sync.sqlite3"
        self.invite = "临时邀请码"
        self.credentials = {"username": "Learner", "password": "test-password-only"}
        self.client = await self.service(self.invite)

    async def service(self, invite, origins=None):
        with patch.dict(os.environ, LF_SYNC_DB=str(self.path), LF_SYNC_INVITE=invite):
            if origins is None:
                os.environ.pop("LF_SYNC_ALLOWED_ORIGINS", None)
            else:
                os.environ["LF_SYNC_ALLOWED_ORIGINS"] = origins
            app = sync_server.create_app()
        await self.stack.enter_async_context(app.router.lifespan_context(app))
        client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test/sync/")
        return await self.stack.enter_async_context(client)

    async def register(self, username="Learner"):
        body = dict(self.credentials, username=username, invite=self.invite)
        response = await self.client.post("register", json=body)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        return response.json()

    async def test_registration_guards_and_redaction(self):
        closed = await self.service("")
        self.assertEqual((await closed.get("health")).json(), {"ok": True, "registration_open": False})
        data = dict(self.credentials, invite="wrong")
        self.assertEqual((await closed.post("register", json=data)).status_code, 403)
        self.assertEqual((await self.client.post("register", json=data)).status_code, 403)
        invalid = dict(data, username="xy", extra="sensitive-field")
        response = await self.client.post("register", json=invalid)
        self.assertEqual(response.status_code, 422)
        self.assertNotIn(data["password"], response.text)
        self.assertNotIn(invalid["extra"], response.text)
        self.assertEqual((await self.client.get("snapshot")).status_code, 401)
        self.assertEqual((await self.client.post("http://test/v1/chat/completions", json={})).status_code, 404)

    async def test_case_insensitive_registration_is_atomic(self):
        async def create(username):
            body = dict(self.credentials, username=username, invite=self.invite)
            return await self.client.post("register", json=body)

        responses = await asyncio.gather(create("Learner"), create("learner"))
        self.assertCountEqual([response.status_code for response in responses], [200, 409])
        session = next(response.json() for response in responses if response.status_code == 200)
        self.assertEqual(session["username"], "learner")
        with closing(sqlite3.connect(self.path)) as db:
            verifier, hash_salt = db.execute("SELECT password_hash, hash_salt FROM accounts").fetchone()
            self.assertEqual(len(verifier), 32)
            self.assertNotEqual(hash_salt, base64.urlsafe_b64decode(session["salt"] + "="))
            self.assertEqual(db.execute("SELECT count(*) FROM sessions").fetchone()[0], 1)
        for secret in (session["token"], self.credentials["password"], self.invite):
            self.assertNotIn(secret.encode(), self.path.read_bytes())

    async def test_relogin_revocation_and_expiry(self):
        first = await self.register()
        wrong = dict(self.credentials, password="wrong-password")
        self.assertEqual((await self.client.post("login", json=wrong)).status_code, 401)
        second = (await self.client.post("login", json=self.credentials)).json()
        self.assertEqual(first["salt"], second["salt"])
        self.assertNotEqual(first["token"], second["token"])
        self.assertEqual((await self.client.post("logout", headers=bearer(first))).status_code, 200)
        self.assertEqual((await self.client.get("snapshot", headers=bearer(first))).status_code, 401)
        self.assertEqual((await self.client.get("snapshot", headers=bearer(second))).status_code, 200)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("UPDATE sessions SET expires_at = 0")
        self.assertEqual((await self.client.get("snapshot", headers=bearer(second))).status_code, 401)

    async def test_account_isolation_and_persistence(self):
        alice, bob = await asyncio.gather(self.register("alice"), self.register("Bob"))
        payload = envelope(b"alice")
        data = {"payload": payload, "revision": 0}
        saved = await self.client.put("snapshot", json=data, headers=bearer(alice))
        self.assertEqual(saved.json()["revision"], 1)
        self.assertIsNotNone(datetime.fromisoformat(saved.json()["updated_at"]).tzinfo)
        restarted = await self.service("")
        actual = (await restarted.get("snapshot", headers=bearer(alice))).json()
        self.assertEqual(actual, dict(saved.json(), payload=payload))
        initial = {"payload": None, "revision": 0, "updated_at": None}
        self.assertEqual((await restarted.get("snapshot", headers=bearer(bob))).json(), initial)
        data["username"] = "alice"
        bad = await restarted.put("snapshot", json=data, headers=bearer(bob))
        self.assertEqual(bad.status_code, 422)
        self.assertNotIn(payload, bad.text)
        self.assertEqual((await restarted.get("snapshot", headers=bearer(alice))).json(), actual)

    async def test_concurrent_writes_and_versioned_clear(self):
        headers = bearer(await self.register())
        updates = [{"revision": 0, "payload": envelope(bytes([n]))} for n in range(6)]
        responses = await asyncio.gather(*(
            self.client.put("snapshot", json=body, headers=headers) for body in updates
        ))
        codes = [r.status_code for r in responses]
        self.assertCountEqual(codes, [200] + [409] * 5)
        saved = (await self.client.get("snapshot", headers=headers)).json()
        self.assertEqual(saved["payload"], updates[codes.index(200)]["payload"])
        stale = await self.client.request("DELETE", "snapshot", json={"revision": 0}, headers=headers)
        self.assertEqual(stale.status_code, 409)
        cleared = await self.client.request("DELETE", "snapshot", json={"revision": 1}, headers=headers)
        self.assertEqual(cleared.json()["revision"], 2)
        empty = await self.client.get("snapshot", headers=headers)
        self.assertEqual(empty.json(), dict(cleared.json(), payload=None))
        stale = await self.client.put("snapshot", json=updates[0], headers=headers)
        self.assertEqual(stale.status_code, 409)

    async def test_account_deletion_requires_password_and_revokes_all_sessions(self):
        first = await self.register()
        second = (await self.client.post("login", json=self.credentials)).json()
        data = {"revision": 0, "payload": envelope(b"account data")}
        await self.client.put("snapshot", json=data, headers=bearer(first))
        for password, status in [("wrong-password", 403), (self.credentials["password"], 200)]:
            result = await self.client.request(
                "DELETE", "account", json={"password": password}, headers=bearer(first)
            )
            self.assertEqual(result.status_code, status)
        for session in (first, second):
            self.assertEqual((await self.client.get("snapshot", headers=bearer(session))).status_code, 401)
        self.assertEqual((await self.client.post("login", json=self.credentials)).status_code, 401)
        new = await self.register()
        self.assertNotEqual(new["salt"], first["salt"])
        self.assertIsNone((await self.client.get("snapshot", headers=bearer(new))).json()["payload"])

    async def test_envelope_and_body_size_limits(self):
        headers = bearer(await self.register())
        for payload, status in [
            ('{"vocab":[]}', 422),
            ("LF1.abc.abcd", 422),
            (envelope(b""), 422),
            (envelope(b"ok") + "%", 422),
            ("x" * (sync_server.MAX_PAYLOAD + 1), 413),
        ]:
            data = {"revision": 0, "payload": payload}
            response = await self.client.put("snapshot", json=data, headers=headers)
            self.assertEqual(response.status_code, status)
        self.assertEqual((await self.client.get("snapshot", headers=headers)).json()["revision"], 0)

        async def chunks():
            for _ in range(6):
                yield b"x" * (1024 * 1024)

        response = await self.client.put("snapshot", content=chunks(), headers=headers)
        self.assertEqual(response.status_code, 413)
        response = await self.client.post("login", json={"password": "z" * 8193})
        self.assertEqual(response.status_code, 413)

    async def test_registration_throttling(self):
        data = dict(self.credentials, invite="wrong")
        for _ in range(5):
            self.assertEqual((await self.client.post("register", json=data)).status_code, 403)
        response = await self.client.post("register", json=data)
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers["Retry-After"], "300")

    async def test_login_throttling_precedes_expensive_hashing(self):
        with patch.object(sync_server, "password_hash") as derive:
            for _ in range(10):
                response = await self.client.post("login", json=self.credentials)
                self.assertEqual(response.status_code, 401)
            same_user = dict(self.credentials, username="LEARNER")
            response = await self.client.post("login", json=same_user)
            self.assertEqual(response.status_code, 429)
            self.assertEqual(derive.call_count, 10)

    async def test_cors_defaults_and_override(self):
        custom = await self.service("", "https://app.example.org")
        for client, origin, status in [
            (self.client, "https://airzhixian-cloud.github.io", 200),
            (self.client, "http://127.0.0.1:3000", 200),
            (self.client, "https://unknown.example.org", 400),
            (custom, "https://app.example.org", 200),
            (custom, "http://localhost:3000", 400),
        ]:
            headers = {
                "Origin": origin,
                "Access-Control-Request-Method": "DELETE",
                "Access-Control-Request-Headers": "authorization,content-type",
            }
            self.assertEqual((await client.options("snapshot", headers=headers)).status_code, status)
