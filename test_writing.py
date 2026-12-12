"""Writing coach UI regressions using the demo and a local model fixture."""
import json
import unittest
from test_ui import BrowserTestCase, expect


class WritingCoachTests(BrowserTestCase):
    def setUp(self):
        super().setUp()
        self.page.set_viewport_size({"width": 375, "height": 810})
        self.find = self.page.locator

    def analyze(self, text):
        self.find("#editor").fill(text)
        super().analyze()

    def test_targeted_grammar_and_saved_rule_transfer(self):
        self.analyze("She go to school.")
        expect(self.find("#polishedText")).to_have_text("She goes to school.")
        expect(self.find("#coachTopic")).to_contain_text("第三人称")
        self.find("#coachInput").fill("study")
        self.find("#coachQuiz button[type=submit]").click()
        expect(self.find("#coachFeedback")).to_contain_text("重试")
        self.find("#coachInput").fill("studies")
        self.find("#coachQuiz button[type=submit]").click()
        expect(self.find("#coachFeedback")).to_contain_text("答对了")
        self.find("#issueList").get_by_text("收藏纠错").click()
        self.analyze("Tomorrow is Friday.")
        expect(self.find("#coachBasis")).to_contain_text("收藏过的错因")

    def test_profile_persists_and_guides_offline_practice(self):
        self.find("#coachSettings summary").click()
        self.find("#coachLevel").select_option("A2")
        self.find("#coachPurpose").select_option("work")
        self.find("#coachFocus").select_option("organization")
        self.page.reload()
        expect(self.find("#coachProfileLabel")).to_contain_text("A2 · 工作邮件 · 衔接与结构")
        self.analyze("Here is my draft.")
        expect(self.find("#coachQuestion")).to_contain_text("budget")
        expect(self.find("#coachHint")).to_contain_text("H 开头")
        self.find("#coachShow").click()
        expect(self.find("#coachFeedback")).to_have_text("参考答案：However")
        self.assertEqual(self.page.evaluate("document.documentElement.scrollWidth"), 375)
        self.find("#coachSettings summary").click()
        self.find("#coachLevel").select_option("C1")
        self.analyze("Here is my draft.")
        expect(self.find("#coachQuestion")).to_contain_text("pilot")
        expect(self.find("#coachHint")).to_contain_text("进阶挑战")

    def test_model_receives_target_only_and_old_or_partial_lessons_fall_back(self):
        requests = []
        model_lesson = {
            "topic": "区分比较与转折", "rule": "用 whereas 对比两个事实。",
            "example": "The first trial succeeded, whereas the second failed.",
            "question": "One trial succeeded, ___ the other failed.（而，用 w 开头）",
            "answer": "whereas",
        }
        self.page.evaluate("""store.set('cfg', {provider:'custom',base:'http://localhost/v1',
                                model:'fixture-model',key:''})""")
        self.page.reload()
        self.find("#coachSettings summary").click()
        self.find("#coachLevel").select_option("C1")
        self.find("#coachPurpose").select_option("study")
        self.find("#coachFocus").select_option("organization")
        self.page.evaluate("""addVocab({word:'agree',kind:'mistake',original:'I am agree',
                                    cn:'私密笔记',example:'Private writing sample'})""")

        def model(route):
            requests.append(route.request.post_data_json["messages"])
            response = {"polished": "Good work.", "issues": [], "translations": []}
            if len(requests) == 1:
                response["lesson"] = model_lesson
            elif len(requests) == 2:
                response["lesson"] = {"topic": ["unexpected model output"]}
            route.fulfill(json={"choices": [{"message": {"content": json.dumps(response)}}]})

        self.page.route("http://localhost/v1/chat/completions", model)
        self.analyze("First draft.")
        expect(self.find("#coachTopic")).to_contain_text(model_lesson["topic"])
        system = requests[0][0]["content"]
        for expected in ("C1", "study", "organization", "agree 直接作谓语"):
            self.assertIn(expected, system)
        for private_value in ("私密笔记", "Private writing sample", "I am agree"):
            self.assertNotIn(private_value, system)
        self.assertEqual(requests[0][-1]["content"], "First draft.")
        for text in ("Second draft.", "Third draft."):
            self.analyze(text)
            expect(self.find("#polishedText")).to_have_text("Good work.")
            expect(self.find("#coachTopic")).to_contain_text("推论")


if __name__ == "__main__":
    unittest.main()
