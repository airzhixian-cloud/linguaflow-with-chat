"""Offline browser regressions. Run with python -m unittest test_ui."""
import shutil
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

try:
    from playwright.sync_api import expect, sync_playwright
except ImportError:
    expect = sync_playwright = None


@unittest.skipUnless(sync_playwright, "Install Playwright to run browser tests")
class BrowserTestCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        playwright = sync_playwright().start()
        cls.addClassCleanup(playwright.stop)
        chromium = shutil.which("chromium") or playwright.chromium.executable_path
        if not Path(chromium).is_file():
            raise unittest.SkipTest("Install Chromium to run browser tests")
        cls.browser = playwright.chromium.launch(executable_path=chromium)
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.page = self.browser.new_page(timezone_id="Asia/Shanghai")
        self.addCleanup(self.page.close)
        # Pause on Sunday to control both in-flight requests and the weekly cutoff.
        sunday = datetime(2026, 12, 6, 4, tzinfo=timezone.utc)
        self.page.clock.install(time=sunday)
        self.page.clock.pause_at(sunday + timedelta(minutes=1))
        # Chromium may restrict file: navigation. Serve the checkout in memory.
        url = "http://localhost/linguaflow.html"
        html = Path(__file__).with_name("linguaflow.html")
        # Only subsequently registered local fixtures may answer requests.
        self.page.route("**/*", lambda route: route.abort())
        self.page.route(url + "*", lambda route: route.fulfill(path=html))
        self.page.goto(url)
        self.editor = self.page.locator("#editor")

    def navigate(self, view):
        self.page.locator(f'#nav a[href="#{view}"]').click()
        expect(self.page.locator(f'.view[data-view="{view}"]')).to_be_visible()

    def analyze(self):
        self.page.locator("#btnAnalyze").click()
        self.page.clock.fast_forward(1000)
        expect(self.page.locator("#analysisBody")).to_be_visible()


class LinguaFlowTests(BrowserTestCase):
    def test_repeat_analysis_preserves_original_and_counts_once(self):
        draft = "Please read teh 报告."
        self.editor.fill(draft)
        for _ in range(2):
            self.analyze()
            expect(self.editor).to_have_value(draft)
        self.page.locator("#btnApplyAll").click()
        expect(self.editor).to_have_value("Please read the report.")
        self.navigate("report")
        expect(self.page.locator("#rpWords")).to_have_text("4")

    def test_pending_analysis_cannot_replace_a_new_draft(self):
        self.editor.fill("Please read teh 报告.")
        self.page.locator("#btnAnalyze").click()
        self.editor.fill("My new draft.")
        self.page.clock.fast_forward(1000)
        expect(self.editor).to_have_value("My new draft.")
        expect(self.page.locator("#btnApplyAll")).to_be_hidden()
        expect(self.page.locator("#t1Count")).to_have_text("0/1")

    def test_reply_stays_in_its_original_scene(self):
        self.navigate("chat")
        self.page.locator("#chatInput").fill("A latte, please.")
        self.page.locator("#btnSend").click()
        self.page.locator('[data-scene="interview"]').click()
        self.page.clock.fast_forward(1000)
        messages = self.page.locator("#chatBody .msg")
        expect(messages).to_have_count(1)
        self.page.locator('[data-scene="cafe"]').click()
        expect(messages).to_have_count(3)
        expect(messages.nth(1)).to_have_text("A latte, please.")

    def test_custom_proxy_without_key_and_json_fallback(self):
        attempts = []

        def model(route):
            attempts.append(route.request)
            if len(attempts) == 1:
                route.fulfill(status=400, body="unsupported response_format")
            else:
                content = '{"polished":"See you!","issues":[],"translations":[]}'
                route.fulfill(json={"choices": [{"message": {"content": content}}]})

        self.page.route("http://localhost/v1/chat/completions", model)
        self.page.locator("#apiBadge").click()
        self.page.locator("#cfgProvider").select_option("custom")
        self.page.locator("#cfgBase").fill("http://localhost/v1")
        self.page.locator("#configForm button.primary").click()
        expect(self.page.locator("#apiState")).to_contain_text("待测试")
        self.editor.fill("See you.")
        self.analyze()
        expect(self.page.locator("#polishedText")).to_have_text("See you!")
        expect(self.page.locator("#apiState")).to_contain_text("已连接")
        self.assertEqual(len(attempts), 2)
        self.assertIn("response_format", attempts[0].post_data_json)
        self.assertNotIn("response_format", attempts[1].post_data_json)
        self.assertNotIn("authorization", attempts[1].headers)

    def configure_astra(self, *responses):
        requests = []

        def model(route):
            requests.append(route.request)
            if len(requests) > len(responses):
                return route.abort()
            status, payload = responses[len(requests) - 1]
            route.fulfill(status=status, json=payload)

        self.page.route("https://api.openai.com/v1/**", model)
        self.page.locator("#apiBadge").click()
        self.page.locator("#cfgProvider").select_option("openai")
        self.page.locator("#modelPresets button").filter(has_text="gpt-6.3-astra").click()
        expect(self.page.locator("#cfgModel")).to_have_value("gpt-6.3-astra")
        self.page.locator("#cfgKey").fill("offline-test-only")
        self.page.locator("#testApi").click()
        expect(self.page.locator("#testApi")).to_be_enabled()
        return requests

    def test_astra_connection_and_writing_use_minimal_chat_requests(self):
        requests = self.configure_astra(
            (200, {"choices": [{"message": {"content": '{"ok":true}'}}]}),
            (200, {"choices": [{"message": {
                "content": '{"polished":"Good morning!","issues":[],"translations":[]}'
            }}]}),
        )
        expect(self.page.locator("#configStatus")).to_contain_text("连接成功")
        self.page.locator("#configForm button.primary").click()
        expect(self.page.locator("#apiState")).to_contain_text("已连接")
        self.editor.fill("Good morning.")
        self.analyze()
        expect(self.page.locator("#polishedText")).to_have_text("Good morning!")
        self.assertEqual(len(requests), 2)
        for request in requests:
            self.assertEqual(request.method, "POST")
            self.assertEqual(request.url, "https://api.openai.com/v1/chat/completions")
            self.assertEqual(set(request.post_data_json), {"model", "messages"})
            self.assertEqual(request.post_data_json["model"], "gpt-6.3-astra")
        self.assertEqual(requests[1].post_data_json["messages"][-1]["content"], "Good morning.")

    def test_astra_can_follow_explicit_responses_endpoint_instruction(self):
        message = ("This model is not supported in the v1/chat/completions endpoint. "
                   "Use the v1/responses endpoint instead.")
        output = {"type": "output_text", "text": '{"ok":true}'}
        requests = self.configure_astra(
            (400, {"error": {"message": message}}),
            (200, {"output": [{"type": "message", "content": [output]}]}),
        )
        expect(self.page.locator("#configStatus")).to_contain_text("连接成功")
        self.assertEqual(len(requests), 2)
        self.assertEqual(requests[0].url, "https://api.openai.com/v1/chat/completions")
        self.assertEqual(requests[1].url, "https://api.openai.com/v1/responses")
        self.assertEqual(requests[1].post_data_json, {
            "model": "gpt-6.3-astra", "input": requests[0].post_data_json["messages"], "store": False,
        })

    def test_astra_unavailable_model_is_reported_without_retry_or_raw_details(self):
        error = {"code": "model_not_found", "message": "private upstream detail"}
        requests = self.configure_astra((404, {"error": error}))
        status = self.page.locator("#configStatus")
        expect(status).to_contain_text("模型")
        expect(status).not_to_contain_text("private upstream detail")
        self.assertEqual(len(requests), 1)

    def test_ignored_duplicate_survives_bulk_apply_and_undo(self):
        self.editor.fill("teh 报告 for teh 会议")
        self.analyze()
        self.page.locator("#issueList").get_by_text("忽略").first.click()
        self.page.locator("#transList .btn").last.click()
        self.page.locator("#btnApplyAll").click()
        expect(self.editor).to_have_value("teh report for the meeting")
        self.page.locator("#undo").click()
        expect(self.editor).to_have_value("teh 报告 for teh meeting")

    def test_mobile_views_fit_screen(self):
        for width, height in [(390, 844), (320, 568)]:
            self.page.set_viewport_size({"width": width, "height": height})
            for view in ("write", "chat", "vocab", "rewrite", "report"):
                with self.subTest(view=view, width=width):
                    self.navigate(view)
                    self.assertLessEqual(self.page.evaluate("document.documentElement.scrollWidth"), width)
                    if view == "chat":
                        button = self.page.locator("#btnSend").bounding_box()
                        nav = self.page.locator("#nav").bounding_box()
                        self.assertLessEqual(button["y"] + button["height"], nav["y"])

    def test_new_week_resets_goals_and_opening_does_not_count_as_practice(self):
        self.editor.fill("Hello world.")
        self.analyze()
        expect(self.page.locator("#t1Count")).to_have_text("1/1")
        self.page.clock.fast_forward(24 * 60 * 60 * 1000)
        self.page.reload()
        expect(self.page.locator("#t1Count")).to_have_text("0/1")
        expect(self.page.locator("#streakNum")).to_have_text("1")
        self.navigate("report")
        expect(self.page.locator("#rpWords")).to_have_text("0")

    def test_review_hides_answers_and_advances_through_due_words(self):
        self.editor.fill("The 报告 for the 会议.")
        self.analyze()
        self.navigate("vocab")
        self.page.locator("#vocabStart").click()
        for word, meaning in (("report", "报告"), ("meeting", "会议")):
            expect(self.page.locator("#vocabPrompt")).to_have_text(word)
            expect(self.page.locator("#vocabMeaning")).to_be_hidden()
            self.page.locator("#vocabReveal").click()
            expect(self.page.locator("#vocabMeaning")).to_contain_text(meaning)
            self.page.locator('[data-rating="good"]').click()
        self.page.reload()
        expect(self.page.locator("#dueCount")).to_have_text("0")
        expect(self.page.locator("#vocabStart")).to_be_disabled()
