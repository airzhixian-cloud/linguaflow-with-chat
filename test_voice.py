"""Voice flows driven by synthetic browser events; no microphone or service required."""
from test_ui import BrowserTestCase, expect


FAKE_SPEECH = """
window.captures = [];
window.readings = [];
window.SpeechRecognition = class {
  start() { captures.push(this); }
  abort() { this.aborted = true; this.onend(); }
  hear(transcript) { this.onresult({results:[[{transcript}]]}); }
};
window.SpeechSynthesisUtterance = class {
  constructor(text) { this.text = text; }
};
Object.defineProperty(window, 'speechSynthesis', {value:{
  speak(utterance) { readings.push(utterance); },
  cancel() { if (readings.length) readings.at(-1).cancelled = true; }
}});
"""


class VoiceTests(BrowserTestCase):
    def setUp(self):
        super().setUp()
        self.page.set_viewport_size({"width": 320, "height": 568})
        self.page.add_init_script(FAKE_SPEECH)
        self.page.reload()
        self.navigate("chat")

    def start_conversation(self):
        self.page.click("#voiceToggle")
        self.page.click("#voiceStart")
        expect(self.page.locator("#voiceToggle")).to_have_attribute("aria-pressed", "true")

    def test_loop_waits_for_permission_then_alternates_and_stops_after_five_turns(self):
        self.page.click("#voiceToggle")
        self.assertEqual(self.page.evaluate("captures.length"), 0)
        self.page.click("#voiceStart")
        for turn in range(1, 6):
            self.page.evaluate("captures.at(-1).hear('A latte please.')")
            self.page.clock.fast_forward(1000)
            self.assertEqual(self.page.evaluate("captures.length"), turn)
            self.assertEqual(self.page.evaluate("readings.length"), turn)
            self.assertEqual(self.page.evaluate("readings.at(-1).text"),
                             self.page.locator(".msg.ai").last.inner_text())
            self.page.evaluate("readings.at(-1).onend()")
            self.page.clock.fast_forward(1000)
        self.assertEqual(self.page.evaluate("captures.length"), 5)
        expect(self.page.locator("#voiceToggle")).to_have_attribute("aria-pressed", "false")

    def test_stopping_and_changing_scene_or_view_discard_late_events(self):
        self.start_conversation()
        self.page.click("#voiceToggle")
        self.page.evaluate("captures.at(-1).hear('Too late')")
        expect(self.page.locator(".msg.user")).to_have_count(0)
        self.start_conversation()
        self.page.evaluate("captures.at(-1).hear('Hello')")
        self.page.click('[data-scene="interview"]')
        self.page.clock.fast_forward(1000)
        self.assertEqual(self.page.evaluate("readings.length"), 0)
        self.start_conversation()
        self.page.evaluate("captures.at(-1).hear('Hello')")
        self.page.clock.fast_forward(1000)
        self.page.click('#nav a[href="#write"]')
        self.assertTrue(self.page.evaluate("readings.at(-1).cancelled"))
        self.page.evaluate("readings.at(-1).onend()")
        self.page.clock.fast_forward(1000)
        self.assertEqual(self.page.evaluate("captures.length"), 3)

    def test_denial_stops_auto_capture_and_dictation_only_fills_the_draft(self):
        self.start_conversation()
        self.page.evaluate("captures[0].onerror({error:'not-allowed'})")
        expect(self.page.locator("#voiceStatus")).to_contain_text("权限")
        self.page.click("#chatMic")
        self.page.evaluate("captures.at(-1).hear('Tea please.')")
        expect(self.page.locator("#chatInput")).to_have_value("Tea please.")
        expect(self.page.locator(".msg.user")).to_have_count(0)

    def test_shadowing_uses_speed_skips_missing_word_and_does_not_send_to_model(self):
        self.page.click("#apiBadge")
        self.page.select_option("#cfgProvider", "proxy")
        self.page.click("#configForm button.primary")
        self.page.click("#voiceToggle")
        expect(self.page.locator("#voiceInfo")).to_contain_text("费用")
        self.page.keyboard.press("Escape")
        requests = []
        self.page.on("request", lambda request: requests.append(request.url))
        self.page.click("#openPractice")
        self.page.fill("#practiceTarget", "One small coffee, please.")
        self.page.select_option("#practiceSpeed", "0.65")
        self.page.click("#practicePlay")
        self.assertEqual(self.page.evaluate("readings[0].rate"), 0.65)
        self.page.evaluate("readings[0].onend()")
        self.page.click("#practiceRecord")
        self.page.evaluate("captures.at(-1).hear('one coffee please')")
        expect(self.page.locator("#practiceFeedback .missed")).to_have_text("small")
        self.page.click("#practiceRecord")
        self.page.evaluate("captures.at(-1).hear('one small coffee please')")
        expect(self.page.locator("#practiceFeedback")).to_contain_text("4 / 4")
        self.assertEqual(requests, [])
        self.assertTrue(self.page.locator("#practiceDialog").evaluate("e => e.scrollWidth <= e.clientWidth"))


class UnsupportedVoiceTests(BrowserTestCase):
    def test_unsupported_recognition_keeps_text_chat_available(self):
        self.page.add_init_script("delete window.SpeechRecognition; delete window.webkitSpeechRecognition;")
        self.page.reload()
        self.navigate("chat")
        self.page.click("#voiceToggle")
        expect(self.page.locator("#voiceStart")).to_be_disabled()
        self.page.keyboard.press("Escape")
        self.page.fill("#chatInput", "Tea please.")
        self.page.click("#btnSend")
        self.page.clock.fast_forward(1000)
        expect(self.page.locator(".msg.ai")).to_have_count(2)
