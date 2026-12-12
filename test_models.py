"""Model diagnostics in Chromium with intercept-only, synthetic provider responses."""
import re

import test_ui


class ModelProbeTests(test_ui.BrowserTestCase):

    def settings(self):
        self.page.locator("#apiBadge").click()
        self.page.locator("#cfgProvider").select_option("openai")
        self.page.locator("#modelPresets button", has_text="gpt-6.3-astra").click()
        self.page.locator("#cfgKey").fill("synthetic-probe-token")

    def test_responses_probe_reports_observed_model_and_preserves_preference(self):
        self.page.set_viewport_size({"width": 320, "height": 640})
        pending = []
        self.page.route("https://api.openai.com/v1/**", lambda route: pending.append(route))
        self.settings()
        self.page.locator("#cfgEndpoint").select_option("responses")
        probe = self.page.locator("#testApi")
        with self.page.expect_request("https://api.openai.com/v1/responses"):
            probe.click()
        test_ui.expect(probe).to_be_disabled()
        self.assertEqual(len(pending), 1)
        body = pending[0].request.post_data_json
        self.assertEqual(body["model"], "gpt-6.3-astra")
        self.assertFalse(body["store"])
        self.assertEqual(set(body), {"model", "input", "store"})
        self.page.clock.fast_forward(250)
        pending[0].fulfill(json={
            "model": "gpt-6.3-astra-2026-12-01",
            "status": "completed",
            "output": [{
                "type": "message",
                "role": "assistant",
                "content": [{"type": "output_text", "text": '{"ok":true}'}],
            }],
        })
        test_ui.expect(self.page.locator("#configStatus")).to_contain_text("连接成功")
        details = self.page.locator("#probeDetails")
        test_ui.expect(details).to_contain_text("/responses")
        test_ui.expect(details).to_contain_text("gpt-6.3-astra-2026-12-01")
        test_ui.expect(details).to_contain_text(re.compile(r"\d+\s*(?:ms|毫秒|秒)"))
        self.assertTrue(self.page.locator("#settings").evaluate("el => el.scrollWidth <= el.clientWidth"))
        test_ui.expect(probe).to_be_enabled()
        self.page.locator("#configForm button.primary").click()
        saved = self.page.evaluate("localStorage.getItem('lf_cfg')")
        self.assertNotIn("synthetic-probe-token", saved)
        self.page.reload()
        self.page.locator("#apiBadge").click()
        test_ui.expect(self.page.locator("#cfgEndpoint")).to_have_value("responses")
        test_ui.expect(self.page.locator("#cfgKey")).to_be_empty()
        self.assertEqual(len(pending), 1)

    def test_probe_checks_expected_reply_and_distinguishes_missing_model(self):
        requests = []

        def upstream(route):
            requests.append(route.request.url)
            reply = '{"ok":false,"debug":"private text"}' if len(requests) == 1 else '{"ok":true}'
            route.fulfill(json={"choices": [{"message": {"content": reply}}]})

        self.page.route("https://api.openai.com/v1/**", upstream)
        self.settings()
        probe = self.page.locator("#testApi")
        probe.click()
        status = self.page.locator("#configStatus")
        test_ui.expect(status).to_have_attribute("data-error", "true")
        self.assertNotIn("private text", status.text_content())
        self.assertEqual(len(requests), 1)
        probe.click()
        test_ui.expect(status).to_contain_text("连接成功")
        details = self.page.locator("#probeDetails")
        test_ui.expect(details).to_contain_text("未提供")
        test_ui.expect(details).to_contain_text("/chat/completions")
        self.assertEqual(requests, ["https://api.openai.com/v1/chat/completions"] * 2)

    def test_explicit_chat_never_switches_endpoint_on_rejection(self):
        requests = []

        def reject(route):
            requests.append(route.request.url)
            route.fulfill(status=400, json={"error": {
                "code": "unsupported_endpoint",
                "message": "Use the Responses API. PRIVATE-DIAGNOSTIC",
            }})

        self.page.route("https://api.openai.com/v1/**", reject)
        self.settings()
        self.page.locator("#cfgEndpoint").select_option("chat")
        self.page.locator("#testApi").click()
        test_ui.expect(self.page.locator("#configStatus")).to_have_attribute("data-error", "true")
        self.assertNotIn("PRIVATE-DIAGNOSTIC", self.page.locator("#settings").inner_text())
        self.assertEqual(requests, ["https://api.openai.com/v1/chat/completions"])

    def test_endpoint_selector_requires_official_base(self):
        self.settings()
        select = self.page.locator("#cfgEndpoint")
        test_ui.expect(select).to_have_value("auto")
        test_ui.expect(select).to_be_visible()
        self.page.locator("#cfgBase").fill("https://example.invalid/v1")
        test_ui.expect(select).to_be_hidden()
        self.page.locator("#cfgProvider").select_option("deepseek")
        test_ui.expect(select).to_be_hidden()
