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
        overrides.enter_context(patch.object(server, "DEFAULT_MODEL", "gpt-4o-mini"))
        self.requests = []
        self.paths = []
        self.responses = []

        def upstream(request):
            self.requests.append(json.loads(request.content))
            self.paths.append(request.url.path)
            response = self.responses.pop(0)
            if isinstance(response, Exception):
                raise response
            return response

        model = partial(httpx.AsyncClient, transport=httpx.MockTransport(upstream))
        overrides.enter_context(patch.object(server.httpx, "AsyncClient", model))

    async def test_english_scene_art_is_served_locally(self):
        response = await self.client.get("/assets/eq/work-feedback.webp")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers["content-type"], "image/webp")
        self.assertTrue(response.content.startswith(b"RIFF"))
        self.assertEqual(self.requests, [])

    async def test_astra_uses_minimal_requests_on_both_routes(self):
        message = {"content": '{"summary":"复习词汇。"}'}
        messages = [{"role": "user", "content": "Return a JSON object."}]
        options = {"temperature": 0.3, "response_format": {"type": "json_object"}}
        with patch.object(server, "DEFAULT_MODEL", "gpt-6.3-astra"):
            for path, body in [
                ("/api/report", {"stats": {"chats": 1}}),
                ("/v1/chat/completions", {"messages": messages, **options}),
                ("/v1/chat/completions", {"messages": messages, "model": "gpt-4o-mini", **options}),
            ]:
                self.responses.append(httpx.Response(200, json={"choices": [{"message": message}]}))
                response = await self.client.post(path, json=body)
                self.assertEqual(response.status_code, 200)
        report, default, explicit = self.requests
        self.assertEqual(set(report), {"model", "messages"})
        self.assertEqual(report["model"], "gpt-6.3-astra")
        self.assertIn("JSON", report["messages"][0]["content"])
        self.assertEqual(default, {"model": "gpt-6.3-astra", "messages": messages})
        self.assertEqual(explicit, {"model": "gpt-4o-mini", "messages": messages, **options})

    async def test_astra_retries_explicit_endpoint_rejection_with_responses(self):
        error = {"message": "This is not a chat model", "param": "model", "code": "model_not_found"}
        output = [
            {"type": "reasoning"},
            {"type": "message", "content": [{"type": "output_text", "text": '{"ok":true}'}]},
        ]
        self.responses.extend([
            httpx.Response(400, json={"error": error}),
            httpx.Response(200, json={"output": output, "status": "completed"}),
        ])
        messages = [{"role": "user", "content": "Return JSON."}]
        body = {"model": "gpt-6.3-astra", "messages": messages}
        with patch.object(server, "OPENAI_BASE", server.OFFICIAL_BASE):
            response = await self.client.post("/v1/chat/completions", json=body)
        self.assertEqual(self.paths, ["/v1/chat/completions", "/v1/responses"])
        self.assertEqual(self.requests[1], {"model": body["model"], "input": messages, "store": False})
        self.assertEqual(response.json()["choices"][0]["message"]["content"], '{"ok":true}')

    async def test_astra_does_not_retry_ambiguous_errors_or_switch_custom_endpoints(self):
        body = {"model": "gpt-6.3-astra", "messages": [{"role": "user", "content": "Hi"}]}
        for base, status, message in [
            ("https://model.invalid/v1", 400, "This is not a chat model"),
            (server.OFFICIAL_BASE, 404, "You do not have access to this model."),
            (server.OFFICIAL_BASE, 400, "Invalid parameters"),
            (server.OFFICIAL_BASE, 429, "Chat completions limit"),
        ]:
            with self.subTest(message=message), patch.object(server, "OPENAI_BASE", base):
                self.responses.append(httpx.Response(status, json={"error": {"message": message}}))
                response = await self.client.post("/v1/chat/completions", json=body)
                self.assertEqual(response.status_code, status)
        self.assertEqual(self.paths, ["/v1/chat/completions"] * 4)

    async def test_model_errors_offer_only_safe_hints(self):
        for status, error, hint in [
            (400, {"param": "temperature", "message": "unsupported value"}, "temperature"),
            (400, {"param": "model", "message": "not a chat model"}, "Chat Completions"),
            (404, {"code": "model_not_found", "message": "model unavailable"}, "模型访问权限"),
        ]:
            with self.subTest(hint=hint):
                error["message"] += " private"
                self.responses.append(httpx.Response(status, json={"error": error}))
                response = await self.client.post("/v1/chat/completions", json={"messages": []})
                self.assertEqual(response.status_code, status)
                self.assertIn(hint, response.json()["detail"])
                self.assertNotIn("private", response.text)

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
