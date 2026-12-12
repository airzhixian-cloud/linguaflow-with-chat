"""Exercise the FastAPI app and its model boundary entirely in memory."""
import json
import unittest
from contextlib import ExitStack
from functools import partial
from unittest.mock import patch

import httpx

import server


class ProxyTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=server.app), base_url="http://test"
        )
        self.addAsyncCleanup(self.client.aclose)
        overrides = ExitStack()
        self.addCleanup(overrides.close)
        overrides.enter_context(patch.object(server, "OPENAI_KEY", "local-test"))
        overrides.enter_context(patch.object(server, "OPENAI_BASE", "https://model.invalid/v1"))
        self.requests = []
        self.responses = []

        def upstream(request):
            self.requests.append(json.loads(request.content))
            response = self.responses.pop(0)
            if isinstance(response, Exception):
                raise response
            return response

        model = partial(httpx.AsyncClient, transport=httpx.MockTransport(upstream))
        overrides.enter_context(patch.object(server.httpx, "AsyncClient", model))

    async def test_format_fallback_preserves_prompt_and_omits_unsupported_field(self):
        self.responses.append(httpx.Response(400, text="unsupported response_format"))
        message = {"content": '{"summary":"继续练习。"}'}
        self.responses.append(httpx.Response(200, json={"choices": [{"message": message}]}))
        response = await self.client.post("/api/report", json={"stats": {"chats": 2}})
        self.assertEqual(response.json(), {"summary": "继续练习。"})
        first, second = self.requests
        self.assertEqual(first.pop("response_format"), {"type": "json_object"})
        self.assertEqual(first, second)

    async def test_client_manages_its_own_format_retry(self):
        self.responses.append(httpx.Response(422, text="unsupported json_object"))
        body = {"messages": [], "response_format": {"type": "json_object"}}
        response = await self.client.post("/v1/chat/completions", json=body)
        self.assertEqual(response.status_code, 422)
        self.assertIn("response_format", response.json()["detail"])
        self.assertEqual(len(self.requests), 1)

    async def test_rate_limit_is_preserved_by_both_routes(self):
        for path, body in [
            ("/v1/chat/completions", {"messages": []}),
            ("/api/analyze", {"text": "Hello"}),
        ]:
            with self.subTest(path=path):
                self.responses.append(httpx.Response(429, text="private", headers={"Retry-After": "5"}))
                response = await self.client.post(path, json=body)
                self.assertEqual(response.status_code, 429)
                self.assertEqual(response.headers["Retry-After"], "5")
                self.assertNotIn("private", response.text)

    async def test_timeout(self):
        self.responses.append(httpx.ReadTimeout("private"))
        response = await self.client.post("/api/rewrite", json={"text": "Hi!"})
        self.assertEqual(response.status_code, 504)
        self.assertNotIn("private", response.text)

    async def test_invalid_structured_output(self):
        message = {"content": '{"reply": 42}'}
        self.responses.append(httpx.Response(200, json={"choices": [{"message": message}]}))
        body = {"scene": "cafe", "history": [{"role": "user", "content": "Hi!"}]}
        response = await self.client.post("/api/chat", json=body)
        self.assertEqual(response.status_code, 502)

    async def test_missing_configuration_makes_no_upstream_call(self):
        with patch.object(server, "OPENAI_KEY", ""):
            response = await self.client.post("/api/analyze", json={"text": "Hello"})
        self.assertEqual(response.status_code, 503)
        self.assertFalse(self.requests)
