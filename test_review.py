"""Offline regression tests for LinguaFlow's review scheduler and weekly feedback."""
import json
from test_ui import BrowserTestCase, expect


DAY = 86_400_000


class ReviewTests(BrowserTestCase):
    def setUp(self):
        super().setUp()
        self.find = self.page.locator

    def import_cards(self, cards):
        self.find("#vocabFile").set_input_files({
            "name": "words.json",
            "mimeType": "application/json",
            "buffer": json.dumps(cards).encode(),
        })

    def cards(self):
        return self.page.evaluate("JSON.parse(localStorage.lf_vocab)")

    def spell(self, answer):
        self.find("#vocabSpelling").fill(answer)
        self.find("#vocabSpelling").press("Enter")
        expect(self.find("#vocabMeaning")).to_be_visible()

    def test_spelling_review_and_targeted_recovery_on_mobile(self):
        self.page.set_viewport_size({"width": 320, "height": 568})
        self.navigate("report")
        expect(self.find("#quizRate")).to_have_text("—")
        self.find("#reportQuiz").click()
        self.find('#vocabForm [name="word"]').fill("take care")
        self.find('#vocabForm [name="cn"]').fill("保重")
        self.find("#vocabForm button").click()
        self.find("#vocabQuiz").click()
        expect(self.find("#vocabPrompt")).to_have_text("保重")
        expect(self.find("#vocabMeaning")).to_be_hidden()
        self.spell("take car")
        expect(self.find("#vocabMeaning")).to_contain_text("take care")
        self.assertEqual(self.cards()[0]["memory"]["interval"], 60_000)
        self.find("#vocabNext").click()
        expect(self.find("#vocabWeakCount")).to_have_text("1")
        self.page.reload()
        self.navigate("report")
        expect(self.find("#quizRate")).to_have_text("0%")
        expect(self.find("#selfRate")).to_have_text("—")
        self.find("#reportPractice").click()
        expect(self.find("#vocabProgress")).to_contain_text("薄弱词")
        due = self.cards()[0]["nextReview"]
        self.spell(" TAKE   Care ")
        expect(self.find("#vocabVerdict")).to_have_text("答对了")
        self.assertEqual(self.cards()[0]["nextReview"], due)
        self.assertEqual(self.page.evaluate("document.documentElement.scrollWidth"), 320)
        self.find("#vocabNext").click()
        self.page.clock.fast_forward(61_000)
        self.find("#vocabStart").click()
        self.find("#vocabReveal").click()
        self.find('[data-rating="good"]').click()
        card = self.cards()[0]
        self.assertLess(card["memory"]["interval"], DAY)
        self.assertLess(card["memory"]["weak"], 2)
        self.navigate("report")
        expect(self.find("#quizRate")).to_have_text("50%")
        expect(self.find("#selfRate")).to_have_text("100%")
        expect(self.find("#rpReviews")).to_have_text("3")
        self.assertEqual(self.page.evaluate("document.documentElement.scrollWidth"), 320)

    def test_memory_intervals_and_legacy_card_import(self):
        self.navigate("vocab")
        now = self.page.evaluate("Date.now()")
        self.import_cards([
            {"word": "meeting", "cn": "会议", "level": 2, "nextReview": now},
            {"word": "report", "cn": "报告", "level": 2, "nextReview": now - 3 * DAY},
        ])
        self.find("#vocabStart").click()
        for expected in ("report", "meeting"):
            expect(self.find("#vocabPrompt")).to_have_text(expected)
            self.find("#vocabReveal").click()
            self.find('[data-rating="good"]').click()
        meeting, report = self.cards()
        self.assertEqual(meeting["level"], 3)
        self.assertGreater(report["nextReview"], meeting["nextReview"])
        restored = dict(meeting, word="gathering")
        self.import_cards([restored])
        expect(self.find("#vocabTotal")).to_have_text("3")
        self.assertEqual(self.cards()[-1], restored)
        restored["memory"]["correct"] = 4
        self.import_cards([{"word": "new"}, restored])
        expect(self.find("#vocabNotice")).to_contain_text("导入失败")
        self.assertEqual(len(self.cards()), 3)

    def test_retry_after_storage_error_records_one_answer(self):
        self.navigate("vocab")
        self.import_cards([{"word": "meeting", "cn": "会议"}])
        self.find("#vocabQuiz").click()
        self.page.evaluate("""() => {
            const write = Storage.prototype.setItem;
            Storage.prototype.setItem = function(key, value) {
                if (key === 'lf_stats') {
                    Storage.prototype.setItem = write;
                    throw new DOMException('full', 'QuotaExceededError');
                }
                return write.call(this, key, value);
            };
        }""")
        self.find("#vocabSpelling").fill("meeting")
        self.find("#vocabSpelling").press("Enter")
        expect(self.find("#vocabSpelling")).to_be_visible()
        self.assertNotIn("memory", self.cards()[0])
        self.spell("meeting")
        self.assertEqual(self.cards()[0]["memory"]["attempts"], 1)
        self.navigate("report")
        expect(self.find("#rpReviews")).to_have_text("1")

    def test_correction_case_and_same_weekdays_across_boundary(self):
        self.navigate("vocab")
        self.import_cards([{"word": "I", "original": "i", "kind": "mistake"}])
        self.find("#vocabWeak").click()
        self.spell("i")
        expect(self.find("#vocabVerdict")).to_have_attribute("data-wrong", "true")
        self.find("#vocabNext").click()
        self.page.clock.fast_forward(DAY)
        self.navigate("report")
        expect(self.find("#quizTrend")).not_to_contain_text("上周同期")
        self.find("#reportQuiz").click()
        self.spell("I")
        self.find("#vocabNext").click()
        self.navigate("report")
        expect(self.find("#quizRate")).to_have_text("100%")
        self.page.clock.fast_forward(6 * DAY)
        self.page.reload()
        expect(self.find("#quizTrend")).to_contain_text("上周同期 0%")
        expect(self.find("#selfRate")).to_have_text("—")
