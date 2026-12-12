"""Exercise the shared chat, bilingual EQ coaching and private learning data.

API and speech fixtures do not send material to external services.
"""
import json
import re

from test_ui import BrowserTestCase, expect
from test_voice import FAKE_SPEECH


def ai_turn(quote="I can't come in"):
    return {
        "replies": [{"text": "Could we agree on a handoff time?",
                     "translation": "我们可以确认交接时间吗？", "state": "愿意讨论"}],
        "correction": "by 后接截止时间。",
        "english": "用 hand over 表达移交。",
        "communication": "决定说得很明确，下一步可以商量交接。",
        "better": "I can't come in, but I can hand over my notes by Friday.",
        "phrase": "hand over", "meaning": "移交",
        "observations": [{"level": 4, "quote": quote, "reason": "明确拒绝"},
                         {"level": None, "quote": "", "reason": "还没有讨论替代安排"}],
    }


class EQTests(BrowserTestCase):
    def setUp(self):
        super().setUp()
        self.page.set_default_timeout(4000)
        self.errors = []
        self.page.on("pageerror", lambda error: self.errors.append(str(error)))
        self.page.on("dialog", lambda dialog: dialog.accept())
        self.navigate("chat")
        self.page.click("#eqEnter")
        expect(self.page.locator("#eqGrid .eq-scene")).to_have_count(18)

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def data(self):
        return self.page.evaluate("learningData.read().eqCoach")

    def section(self, name):
        self.page.click(f'#eqNav [data-section="{name}"]')

    def pick(self, scene="work-reject", mode="normal", skill=None):
        self.page.click(f'[data-id="{scene}"] .eq-scene-link')
        if mode != "normal":
            self.page.select_option("#eqMode", mode)
        if skill:
            self.page.select_option("#eqSkill", skill)

    def start(self, *args, **kwargs):
        self.pick(*args, **kwargs)
        self.page.click("#eqStart")

    def send(self, text):
        self.page.fill("#chatInput", text)
        self.page.click("#btnSend")
        expect(self.page.locator("#btnSend")).to_be_enabled()

    def complete(self):
        self.page.click("#eqReview")
        self.page.click("#eqComplete")
        expect(self.page.locator("#eqRetry")).to_be_visible()

    def configure(self, *responses):
        requests = []

        def model(route):
            requests.append(route.request)
            if len(requests) > len(responses):
                return route.abort()
            data = responses[len(requests) - 1]
            if isinstance(data, int):
                return route.fulfill(status=data, json={"error": {"message": "REDACT_PRIVATE"}})
            route.fulfill(json={"choices": [{"message": {"content": json.dumps(data)}}]})

        self.page.route("https://api.openai.com/v1/**", model)
        self.page.click("#openSettings")
        self.page.select_option("#cfgProvider", "openai")
        self.page.locator("#modelPresets button").filter(has_text="gpt-6.3-astra").click()
        self.page.fill("#cfgKey", "test-only-no-real-credentials")
        self.page.click("#configForm button.primary")
        return requests

    def test_offline_coaching_phrase_voice_retry_and_statistics(self):
        page = self.page
        page.add_init_script(FAKE_SPEECH)
        page.reload()
        self.start()
        expect(page.locator(".msg.ai")).to_contain_text("Monday")
        page.click(".msg.ai summary")
        expect(page.locator(".msg.ai")).to_contain_text("周六")
        page.click("#chatMic")
        page.evaluate("captures.at(-1).hear('i cant come in on Saturday. I can help on Friday.')")
        expect(page.locator(".msg.user")).to_have_count(0)
        page.click("#btnSend")
        expect(page.locator(".msg.ai").last).to_contain_text("couple of hours")
        notes = page.locator("#eqCoach")
        expect(notes).to_contain_text("cant → can't")
        expect(notes).to_contain_text("坚定拒绝")
        page.get_by_text("查看措辞线索", exact=True).click()
        expect(notes.locator("blockquote")).to_have_count(2)
        notes.get_by_role("button", name="跟读", exact=True).click()
        expect(page.locator("#practiceTarget")).to_have_value(re.compile("hand over"))
        page.click("#practicePlay")
        self.assertIn("hand over", page.evaluate("readings[0].text"))
        page.keyboard.press("Escape")
        notes.get_by_text("加入词汇本", exact=True).click()
        self.assertEqual(page.evaluate("state.vocab[0].word"), "hand over")
        page.click("#eqReview")
        page.fill("#eqReflection0", "private-reflection")
        page.click("#eqComplete")
        page.click("#eqRetry")
        page.click("#eqRedo")
        expect(page.locator(".eq-original")).to_contain_text("i cant")
        self.send("I'm not available on Saturday. I can finish the notes on Friday.")
        self.complete()
        expect(page.locator("#eqDialog")).to_contain_text("两次表达对照")
        self.assertNotIn("i cant", page.evaluate("JSON.stringify(localStorage)"))
        page.check("#eqRetain")
        self.assertIn("i cant", self.data()["logs"][-1]["pair"]["before"])
        page.uncheck("#eqRetain")
        self.assertNotIn("pair", self.data()["logs"][-1])
        self.assertEqual(self.data()["logs"][-1]["levels"], [None, None])
        self.assertNotIn("private-reflection", page.evaluate("JSON.stringify(localStorage)"))
        page.click("#eqClose")
        self.navigate("report")
        expect(page.locator("#rpChats")).to_have_text("2")
        expect(page.locator("#eqReport")).to_contain_text("2 次沟通复盘")
        page.click("#eqReportOpen")
        expect(page.locator("#eqPeriod")).to_have_value("7")
        self.assertEqual(len(self.data()["logs"]), 2)

    def test_all_scenes_english_examples_and_skill_toolbox(self):
        page = self.page
        ids = page.locator(".eq-scene").evaluate_all("list => list.map(el=>el.dataset.id)")
        self.assertEqual(len(set(ids)), 18)
        for key in ids:
            with self.subTest(scene=key):
                self.start(key)
                expect(page.locator("#chatBody .msg.ai")).to_contain_text(re.compile(r"[A-Za-z]{3}"))
                page.get_by_text("看看如何开口", exact=True).click()
                sample = page.locator("#eqCoach .eq-english").inner_text()
                phrase = page.locator("#eqCoach .eq-phrase b").inner_text()
                self.assertIn(phrase.lower(), sample.lower())
                self.assertNotRegex(sample, r"[\u3400-\u9fff]")
                page.click("#eqBack")
        self.section("skills")
        expect(page.locator("[data-skill]")).to_have_count(9)
        page.locator('[data-skill="validate"]').get_by_text("练习这个技能").click()
        expect(page.locator("#eqSkill")).to_have_value("validate")

    def test_switching_modes_keeps_drafts_separate_and_supports_swap_and_group(self):
        page = self.page
        page.click("#basicChat")
        page.fill("#chatInput", "a coffee draft")
        page.click("#eqEnter")
        self.start(mode="swap")
        expect(page.locator("#eqInfo")).to_contain_text("你是主管")
        expect(page.locator(".msg.ai")).to_have_count(0)
        page.fill("#chatInput", "a manager draft")
        page.click("#basicChat")
        expect(page.locator("#chatInput")).to_have_value("a coffee draft")
        page.click("#eqEnter")
        expect(page.locator("#chatInput")).to_have_value("a manager draft")
        self.send("I'm worried about the demo. Could you show us the notes?")
        expect(page.locator("#chatBody .msg.ai")).to_contain_text("员工")
        page.click("#eqBack")
        self.start(mode="group")
        self.send("I can't come in. I can send the notes today.")
        expect(page.locator(".msg.ai")).to_have_count(3)
        expect(page.locator(".msg.ai").last).to_contain_text("项目负责人")
        page.select_option("#eqTo", "other")
        self.send("How can I help you?")
        expect(page.locator(".msg.ai")).to_have_count(4)
        expect(page.locator(".msg.user").last).to_contain_text("我 → 项目负责人")
        page.click("#eqRetryTurn")
        page.click("#eqRedo")
        expect(page.locator("#eqTo")).to_have_value("other")
        expect(page.locator(".eq-original")).to_contain_text("How can I help")
        expect(page.locator("#chatBody")).to_contain_text("回看前情")
        self.send("Can I call you by noon?")
        self.complete()
        self.assertEqual(self.data()["logs"][0]["turns"], 1)
        self.assertEqual(page.evaluate("state.stats.chats"), 4)

    def test_bookmarks_story_redaction_manual_scene_and_replay(self):
        page = self.page
        page.fill("#eqSearch", "hand over")
        expect(page.locator(".eq-scene")).to_have_count(1)
        page.locator(".eq-star").click()
        page.fill("#eqSearch", "")
        page.get_by_text("我的收藏", exact=True).click()
        expect(page.locator(".eq-scene")).to_have_count(1)
        page.click("#eqCreate")
        page.fill("#eqStory", "我想拒绝加班。主管 13912341234 user@example.com 微信 test12345")
        page.get_by_text("隐藏联系方式", exact=True).click()
        self.assertNotRegex(page.input_value("#eqStory"), r"1391234|user@|test12345")
        page.click("#eqManual")
        expect(page.locator("#eqSkill")).to_have_value("boundary")
        page.fill("#eqTitle", "<img onerror=alert(1)>")
        page.select_option("#eqMode", "replay")
        page.fill("#eqOriginal", "ORIGINAL_PRIVATE")
        page.fill("#eqCue", "Could you work on Sunday?")
        page.check("#eqSaveScene")
        page.click("#eqStart")
        expect(page.locator("#eqInfo img")).to_have_count(0)
        expect(page.locator(".msg.ai")).to_contain_text("Sunday")
        expect(page.locator(".eq-original")).to_contain_text("ORIGINAL_PRIVATE")
        self.send("这周末我不能参加，我需要休息。")
        expect(page.locator("#eqCoach")).to_contain_text("把关键意思说成英语")
        self.complete()
        self.assertNotIn("ORIGINAL_PRIVATE", json.dumps(self.data()))
        page.reload()
        page.get_by_text("我创建的", exact=True).click()
        expect(page.locator(".eq-scene")).to_have_count(1)
        self.assertEqual(self.data()["favorites"], ["work-reject"])
        page.locator(".eq-scene-link").click()
        page.get_by_text("删除情境", exact=True).click()
        self.assertFalse(self.data()["scenes"])

    def test_astra_turn_and_review_validate_exact_evidence_and_exclude_private_notes(self):
        bad_review = dict(ai_turn("hello from another speaker"), turn=1, strategy="策略",
                          summary="摘要", next_step="周五交接")
        review = dict(bad_review, observations=ai_turn()["observations"])
        requests = self.configure(ai_turn(), bad_review, review)
        page = self.page
        self.start()
        self.send("I can't come in on Saturday.")
        expect(page.locator(".msg.ai").last).to_contain_text("handoff time")
        expect(page.locator("#eqCoach")).to_contain_text("决定说得很明确")
        page.get_by_text("查看行为依据", exact=True).click()
        expect(page.locator("#eqCoach")).to_contain_text("4 级")
        self.assertEqual(len(requests), 1)
        page.click("#eqReview")
        page.fill("#eqReflection1", "NEVER_SEND_REFLECTION")
        page.click("#eqAIReview")
        expect(page.locator("#eqNotice")).to_contain_text("引文")
        self.assertEqual(self.data()["logs"], [])
        page.click("#eqAIReview")
        expect(page.locator("#eqDialog")).to_contain_text("周五交接")
        self.assertEqual(self.data()["logs"][0]["levels"], [4, None])
        self.assertEqual(len(requests), 3)
        for req in requests:
            body = req.post_data_json
            self.assertEqual(set(body), {"model", "messages"})
            self.assertEqual(body["model"], "gpt-6.3-astra")
            self.assertNotIn("NEVER_SEND_REFLECTION", req.post_data)
            self.assertNotIn("用 hand over 表达移交", req.post_data)
        payload = json.loads(requests[0].post_data_json["messages"][-1]["content"])
        self.assertEqual(payload["speakers"], ["主管"])
        self.assertEqual(payload["current"]["content"], "I can't come in on Saturday.")
        self.assertEqual(len(payload["scenario"]["criteria"]), 2)
        stored = page.evaluate("JSON.stringify(localStorage)")
        for phrase in ["NEVER_SEND_REFLECTION", "I can't come in", "handoff", "test-only-no-real-credentials"]:
            self.assertNotIn(phrase, stored)

    def test_invalid_quotes_and_legacy_replies_keep_dialogue_without_fabricating_scores(self):
        requests = self.configure(ai_turn("The client demo is on Monday"),
                                  {"reply": "Can we talk about this?", "correction": "PRIVATE_CORRECTION"})
        page = self.page
        self.start()
        self.send("I can't come in.")
        expect(page.locator("#eqCoach")).to_contain_text("未通过核对")
        expect(page.locator(".msg.ai").last).to_contain_text("handoff")
        page.select_option("#correctionMode", "free")
        self.send("Thank you.")
        expect(page.locator("#eqCoach")).not_to_contain_text("PRIVATE_CORRECTION")
        expect(page.locator("#eqCoach")).not_to_contain_text("4 级")
        self.complete()
        self.assertEqual(self.data()["logs"][0]["levels"], [None, None])
        self.assertEqual(len(requests), 2)

    def test_failed_group_restores_draft_and_allows_local_recovery(self):
        requests = self.configure(ai_turn(), 503)
        page = self.page
        self.start(mode="group")
        self.send("I'm not free on Saturday.")
        expect(page.locator("#chatStatus")).to_contain_text("不完整")
        expect(page.locator("#chatInput")).to_have_value("I'm not free on Saturday.")
        self.assertEqual(page.evaluate("state.stats.chats || 0"), 0)
        page.locator("#chatStatus").get_by_text("重试", exact=True).click()
        expect(page.locator("#chatStatus")).to_contain_text("503")
        expect(page.locator("#chatStatus")).not_to_contain_text("REDACT_PRIVATE")
        page.locator("#chatStatus").get_by_text("改用本地练习", exact=True).click()
        page.click("#btnSend")
        expect(page.locator(".msg.ai")).to_have_count(3)
        self.assertEqual(page.evaluate("state.stats.chats"), 1)
        self.assertEqual(len(requests), 2)

    def test_model_change_does_not_forward_old_session_to_new_provider(self):
        requests = self.configure(ai_turn())
        page = self.page
        self.start()
        self.send("I can't come in.")
        page.click("#openSettings")
        page.select_option("#cfgProvider", "custom")
        page.fill("#cfgBase", "http://localhost/v1")
        page.click("#configForm button.primary")
        later = []
        page.on("request", lambda req: later.append(req.url))
        self.send("A private next turn")
        expect(page.locator("#chatStatus")).to_contain_text("模型设置已变化")
        self.assertEqual(later, [])
        self.assertEqual(len(requests), 1)

    def test_scene_generation_and_explicit_local_mode_do_not_send_additional_material(self):
        generated = dict(title="职场讨论", background="团队在讨论加班", userRole="员工", partner="经理",
                         other="主管", otherGoal="I want to keep our deadline.", feelings="PERSONAL_FEELING",
                         persona="可能担心客户要求", goal="说出需要", skill="boundary", difficulty=1,
                         opening="Will you be here this weekend?")
        requests = self.configure({"skill": "constructor"}, generated)
        page = self.page
        page.click("#eqCreate")
        page.fill("#eqStory", "PRIVATE_STORY")
        page.click("#eqGenerate")
        expect(page.locator("#eqNotice")).to_contain_text("技能")
        expect(page.locator("#eqStory")).to_have_value("PRIVATE_STORY")
        page.click("#eqGenerate")
        expect(page.locator("#eqFeelings")).to_have_value("PERSONAL_FEELING")
        expect(page.locator("#eqUseAI")).not_to_be_checked()
        page.click("#eqStart")
        self.send("I won't be there.")
        self.complete()
        self.assertEqual(len(requests), 2)
        self.assertNotIn("PRIVATE_STORY", page.evaluate("JSON.stringify(localStorage)"))
        self.assertNotIn("PERSONAL_FEELING", page.evaluate("JSON.stringify(localStorage)"))

    def test_late_response_does_not_restart_an_abandoned_scene(self):
        page = self.page
        self.configure()
        page.evaluate("""() => {
          window.callLLM = () => new Promise(resolve => { window.releaseEQ = resolve; });
        }""")
        self.start()
        page.fill("#chatInput", "First attempt")
        page.click("#btnSend")
        expect(page.locator("#btnSend")).to_be_disabled()
        page.click("#eqBack")
        self.start("love-fight")
        page.evaluate("data => window.releaseEQ(data)", ai_turn())
        expect(page.locator("#eqInfo")).to_contain_text("冷战")
        expect(page.locator(".msg.user")).to_have_count(0)
        self.assertEqual(page.evaluate("state.stats.chats || 0"), 0)


    def test_plan_advances_once_per_review_and_transfers_on_third_and_fifth(self):
        page = self.page
        self.section("skills")
        page.locator('[data-skill="notice"]').get_by_text("制定计划").click()
        page.fill("#eqTask0", "说出自己的需要")
        page.click("#eqSavePlan")
        self.assertEqual(len(self.data()["plans"]), 1)
        for i, gap in enumerate((0, 1, 2, 4, 7)):
            if gap:
                expect(page.locator(".eq-progress").locator("..")).to_contain_text(f"{gap} 天后")
                page.clock.fast_forward(gap * 86400000)
            stage = page.locator("[data-plan]")
            expect(stage).to_have_text("开始练习")
            stage.click()
            expect(page.locator("#eqSkill")).to_be_disabled()
            expect(page.locator("#eqSkill")).to_have_value("notice")
            transferred = i in (2, 4)
            expect(page.locator("#eqTitle")).to_have_value("和拖延的同事沟通" if transferred else "表达没被满足的需求")
            if not i:
                expect(page.locator("#eqGoal")).to_have_value("说出自己的需要")
            page.click("#eqStart")
            self.send("I feel anxious. I need a clear timeline.")
            self.assertEqual(len(self.data()["logs"]), i)
            self.complete()
            page.click("#eqClose")
            page.click("#eqReview")
            page.click("#eqClose")
            self.assertEqual(len(self.data()["logs"]), i+1)
            page.click("#eqBack")
            self.section("growth")
            expect(page.locator(".eq-progress .done")).to_have_count(i+1)
        expect(page.locator("[data-plan]")).to_have_count(0)
        page.select_option("#eqPeriod", "365")
        expect(page.locator("#eqPane")).to_contain_text("复盘 5 次")
        expect(page.locator("#eqPane")).to_contain_text("五次练习已完成")

    def test_journal_to_editable_draft_with_multiple_moods_and_failed_write(self):
        page = self.page
        self.section("journal")
        page.get_by_text("焦虑", exact=True).click()
        page.get_by_text("期待", exact=True).click()
        page.get_by_label("焦虑的强度").fill("7")
        page.fill("#eqJournaltrigger", "主管约我周末加班 test@example.net")
        page.fill("#eqJournalneed", "I need rest.")
        page.evaluate("""() => {
          const write = Storage.prototype.setItem;
          Storage.prototype.setItem = function(key,value) {
            Storage.prototype.setItem = write;
            throw new DOMException('Quota exceeded','QuotaExceededError');
          };
        }""")
        page.click("#eqSaveJournal")
        expect(page.locator("#eqPane")).to_contain_text("草稿已保留")
        expect(page.locator("#eqJournalneed")).to_have_value("I need rest.")
        page.click("#eqSaveJournal")
        self.assertEqual(self.data()["journal"][0]["emotions"], {"焦虑": 7, "期待": 5})
        page.get_by_text("转为练习情境", exact=True).click()
        expect(page.locator("#eqStory")).to_have_value(re.compile("焦虑 7/10"))
        page.get_by_text("隐藏联系方式", exact=True).click()
        page.click("#eqManual")
        expect(page.locator("#eqDesc")).not_to_have_value(re.compile(r"test@"))
        self.assertIn("test@example.net", self.data()["journal"][0]["trigger"])
        page.click("#eqClose")
        page.locator("#eqEntries").get_by_text("删除", exact=True).click()
        self.assertFalse(self.data()["journal"])

    def test_journal_and_action_opt_in_weekly_report_and_editable_ai_plan(self):
        responses = [
            {"text": "先留出时间。", "line": "I need a moment."},
            {"summary": "本周尝试表达界限。", "line": "Could we meet tomorrow?"},
            {"skill": "validate", "reason": "试试回应感受。", "tasks": ["辨认", "核实", "转移", "重问", "测试"]},
        ]
        calls = self.configure(*responses)
        page = self.page
        self.section("journal")
        page.get_by_text("开心", exact=True).click()
        page.fill("#eqJournaltrigger", "JOURNAL_ONLY_IF_CHOSEN")
        page.click("#eqSaveJournal")
        self.assertFalse(calls)
        page.get_by_text("获取 AI 反馈", exact=True).click()
        self.assertFalse(calls)
        page.get_by_text("发送这篇日记并获取反馈", exact=True).click()
        expect(page.locator("#eqEntries")).to_contain_text("I need a moment.")
        self.section("library")
        self.pick()
        page.uncheck("#eqUseAI")
        page.click("#eqStart")
        self.send("Private unsaved dialogue.")
        self.complete()
        page.get_by_text("记录现实行动", exact=True).click()
        page.fill("#eqOutcome", "ACTION_ONLY_IF_CHOSEN")
        page.click("#eqSaveAction")
        page.click("#eqBack")
        self.section("growth")
        page.get_by_text("AI 周报与计划", exact=True).click()
        page.get_by_text("生成 AI 周报", exact=True).click()
        expect(page.locator("#eqDialog")).to_contain_text("本周尝试")
        self.assertNotIn("ONLY_IF_CHOSEN", calls[1].post_data)
        page.locator("#eqDialog .eq-check input").first.check()
        page.locator("#eqDialog .eq-check input").last.check()
        page.get_by_text("AI 推荐计划", exact=True).click()
        expect(page.locator("#eqTask1")).to_have_value("核实")
        self.assertIn("JOURNAL_ONLY_IF_CHOSEN", calls[2].post_data)
        self.assertIn("ACTION_ONLY_IF_CHOSEN", calls[2].post_data)
        self.assertNotIn("Private unsaved dialogue", calls[2].post_data)
        self.assertFalse(self.data()["plans"])
        page.fill("#eqTask3", "具体问出对方的担忧")
        page.click("#eqSavePlan")
        self.assertEqual(self.data()["plans"][0]["tasks"][3], "具体问出对方的担忧")


    def test_backup_whitelist_legacy_restore_and_clear_only_own_data(self):
        page = self.page
        page.locator('[data-id="family-kid"] .eq-star').click()
        page.evaluate("""() => {
          localStorage.setItem('eq.diary', 'OTHER_APPLICATION');
          const old = learningData.read();
          delete old.eqCoach;
          window.oldVersion = old;
        }""")
        with page.expect_event("load"):
            page.evaluate("learningData.restore(learningData.validate(oldVersion))")
        self.assertEqual(self.data()["favorites"], ["family-kid"])
        page.evaluate("""() => {
          const entry = learningData.read().eqCoach;
          entry.apiKey = 'OMIT_API';
          entry.scenes = [{id:'u-valid',title:'Test',desc:'Brief',userRole:'A',partner:'B',other:'C',
            opening:'Hello',skill:'choice',difficulty:1,persona:'',feelings:'',otherGoal:'',goal:'Ask',
            transcript:'OMIT_CHAT',apiKey:'OMIT_API'}];
          store.set('eqCoach',entry);
        }""")
        self.assertNotIn("OMIT_", json.dumps(self.data()))
        invalid = page.evaluate("""() => {
          const sample = learningData.read();
          const fail = patch => {
            try { learningData.validate({...sample,eqCoach:{...sample.eqCoach,...patch}}); }
            catch { return true; }
            return false;
          };
          return [fail({logs:[{turns:-1}]}), fail({plans:[{}]}), fail({favorites:['../outside']}),
            fail({journal:[{id:'u-abc',emotions:{'焦虑':11}}]}),
            fail({scenes:[{...sample.eqCoach.scenes[0],skill:'__proto__'}]})];
        }""")
        self.assertTrue(all(invalid))
        page.click("#openData")
        page.locator("#dataDialog > details summary").click()
        with page.expect_event("load"):
            page.click("#eraseLocal")
        self.assertEqual(self.data()["favorites"], [])
        self.assertEqual(page.evaluate("localStorage.getItem('eq.diary')"), "OTHER_APPLICATION")

    def test_mobile_room_does_not_overlap_navigation(self):
        page = self.page
        for width, height in [(320, 568), (390, 844), (768, 1024)]:
            page.set_viewport_size({"width": width, "height": height})
            with self.subTest(width=width):
                self.start(mode="group")
                self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width)
                send = page.locator("#btnSend").bounding_box()
                nav = page.locator("#nav").bounding_box()
                self.assertLessEqual(send["y"] + send["height"], nav["y"])
                self.send("I can't come in, but I can help on Friday.")
                page.click("#eqShowNotes")
                expect(page.locator("#eqCoach")).to_be_visible()
                expect(page.locator("#eqCoach")).to_contain_text("沟通策略")
                page.click("#eqShowChat")
                page.click("#eqBack")

    def test_continuous_speech_only_reads_the_partner_and_stops_on_switch(self):
        page = self.page
        page.add_init_script(FAKE_SPEECH)
        page.reload()
        self.start(mode="group")
        page.click("#voiceToggle")
        page.click("#voiceStart")
        page.evaluate("captures.at(-1).hear('I cannot work this weekend.')")
        expect(page.locator(".msg.ai")).to_have_count(3)
        spoken = page.evaluate("readings.at(-1).text")
        self.assertIn("couple of hours", spoken)
        self.assertIn("walk the team", spoken)
        self.assertNotRegex(spoken, r"[\u3400-\u9fff]")
        page.click("#basicChat")
        self.assertTrue(page.evaluate("readings.at(-1).cancelled"))
        page.evaluate("readings.at(-1).onend()")
        page.clock.fast_forward(2000)
        self.assertEqual(page.evaluate("captures.length"), 1)
        expect(page.locator(".msg.user")).to_have_count(0)


    def test_local_follow_up_changes_with_partner_and_goes_to_draft_only(self):
        page = self.page
        self.start()
        self.send("I can't come in this weekend.")
        expect(page.locator("#eqCoach")).to_contain_text("What I can do is")
        page.get_by_text("下一句怎么接", exact=True).click()
        block = page.locator("#chatBody .eq-sample")
        expect(block).to_contain_text("Saturday morning either")
        block.get_by_text("放入草稿", exact=True).click()
        self.assertEqual(page.evaluate("state.stats.chats"), 1)
        expect(page.locator("#chatInput")).to_have_value(re.compile("Saturday morning either"))
        page.click("#btnSend")
        expect(page.locator("#eqCoach .eq-sample")).to_contain_text("Saturday morning either")
        page.get_by_text("下一句怎么接", exact=True).click()
        expect(page.locator("#chatBody .eq-sample")).to_contain_text("send the slides by three")
        self.assertNotIn("Saturday morning either", page.evaluate("JSON.stringify(localStorage)"))
        page.click("#eqRetryTurn")
        page.click("#eqRedo")
        self.send("I can't come in on Saturday morning. I can help on Friday.")
        expect(page.locator(".msg.ai").last).to_contain_text("hand over the slides")
        expect(page.locator("#eqCoach .eq-sample")).to_contain_text("Saturday morning either")

    def test_replayed_earlier_context_never_grants_credit_for_previous_attempt(self):
        page = self.page
        calls = self.configure(ai_turn(), ai_turn("I can help"), ai_turn("I can't come in"))
        self.start()
        self.send("I can't come in, but I can call.")
        self.send("I can help cover your meeting.")
        page.click("#eqRetryTurn")
        page.click("#eqRedo")
        self.send("Let's talk about that deadline.")
        expect(page.locator("#eqCoach")).to_contain_text("引文未通过核对")
        payload = json.loads(calls[-1].post_data_json["messages"][1]["content"])
        self.assertNotIn("I can help cover your meeting.", str(payload))
        self.assertIn("I can't come in, but I can call.", str(payload["history"]))
        self.assertNotIn("notes", payload["history"][1])
        self.complete()
        self.assertEqual(self.data()["logs"][0]["levels"], [None, None])
        self.assertEqual(self.data()["logs"][0]["turns"], 1)
