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
                expect(page.locator("#eqCoach .eq-chinese")).to_have_text(re.compile(r"[\u3400-\u9fff]"))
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
        page.fill("#chatInput", "First attempt with a speling error")
        page.click("#btnSend")
        expect(page.locator("#btnSend")).to_be_disabled()
        page.click("#eqBack")
        self.start("love-fight")
        page.evaluate("data => window.releaseEQ(data)", ai_turn())
        expect(page.locator("#eqInfo")).to_contain_text("冷战")
        expect(page.locator(".msg.user")).to_have_count(0)
        self.assertEqual(page.evaluate("state.stats.chats || 0"), 0)
        self.assertEqual(page.evaluate("state.vocab"), [])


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
        # The URL can change before the hashchange handler switches the chat.
        expect(page.locator("#basicChat")).to_have_attribute("aria-current", "true")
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
        expect(page.locator("#eqCoach .eq-chinese")).to_contain_text("周六上午我也来不了")
        page.get_by_text("下一句怎么接", exact=True).click()
        expect(page.locator("#chatBody .eq-sample")).to_contain_text("send the slides by three")
        expect(page.locator("#chatBody .eq-chinese")).to_contain_text("周五三点前")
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

    def test_partner_original_edits_spoken_chinese_recall_and_retry(self):
        page = self.page
        original = "Are you tired tonight? I am not want to fight,too, yet if you have some opinion you can tell me."
        corrected = "Are you tired tonight? I don't want to fight either. If you have any thoughts, you can tell me."
        self.start("love-fight")
        self.send(original)
        expect(page.locator(".msg.user .eq-raw")).to_have_text(original)
        expect(page.locator(".msg.ai").last).to_contain_text("Can you listen to me first?")
        expect(page.locator("#chatBody .eq-chinese")).to_contain_text("好，我先听你说")
        expect(page.locator(".msg.user mark.eq-grammar").first).to_have_text("I am not want")
        expect(page.locator("#chatBody .eq-fixed")).to_have_text(corrected)
        proof = page.locator("#chatBody .eq-proof")
        expect(proof.locator("details")).not_to_have_attribute("open", "")
        proof.locator("summary").click()
        for item in ["语法", "don’t", "either", "标点", "措辞", "any thoughts"]:
            expect(proof).to_contain_text(item)
        self.assertEqual(page.evaluate("state.vocab"), [])
        notes = page.locator("#eqCoach")
        expect(notes).to_contain_text("怕再吵")
        sample = notes.locator(".eq-sample")
        expect(sample.locator(".eq-english")).to_contain_text("I hear you.")
        expect(sample.locator(".eq-chinese")).to_contain_text("我懂，你是怕咱们又吵起来")
        expect(sample.locator(".eq-tone")).to_contain_text("I hear you")
        sample.get_by_text("看中文回想").click()
        expect(sample.locator(".eq-english")).to_be_hidden()
        expect(sample.locator(".eq-tone")).to_be_hidden()
        expect(sample.locator(".eq-chinese")).to_be_visible()
        sample.get_by_text("显示英文").click()
        notes.get_by_text("对照原句", exact=False).click()
        expect(page.locator("#eqDialog .eq-fixed")).to_have_text(corrected)
        page.click("#eqClose")
        self.complete()
        expect(page.locator("#eqDialog .eq-chinese")).to_contain_text("我懂")
        expect(page.locator("#eqDialog .eq-fixed")).to_have_text(corrected)
        page.click("#eqRetry")
        page.get_by_text("查看参考表达", exact=True).click()
        expect(page.locator("#eqDialog .eq-chinese")).to_contain_text("我懂")
        expect(page.locator("#eqSeedDraft")).not_to_be_checked()
        page.check("#eqSeedDraft")
        page.click("#eqRedo")
        expect(page.locator("#chatInput")).to_have_value(corrected)
        expect(page.locator(".msg.user")).to_have_count(0)
        expect(page.locator(".eq-original")).to_contain_text(original)
        page.click("#btnSend")
        expect(page.locator(".msg.user")).to_contain_text(corrected)
        expect(page.locator("#chatBody .eq-proof")).to_have_count(0)
        self.assertNotIn("Are you tired", page.evaluate("JSON.stringify(localStorage)"))

    def test_collect_spelling_once_filter_review_and_keep_progress(self):
        page = self.page
        self.start("love-fight")
        page.select_option("#correctionMode", "strict")
        self.send("PRIVATE_CONTEXT 我想确认 Did you recieve it? I didn't recieve it.")
        expect(page.locator("#chatBody .eq-proof details")).to_have_attribute("open", "")
        expect(page.locator("#chatBody .eq-fixed")).to_have_text(
            "PRIVATE_CONTEXT 我想确认 Did you receive it? I didn't receive it.")
        expect(page.locator("#chatBody .eq-proof")).to_contain_text("1 词已加入词汇本")
        cards = page.evaluate("learningData.read().vocab")
        self.assertEqual(len(cards), 1)
        self.assertEqual((cards[0]["original"], cards[0]["word"], cards[0]["cn"]), ("recieve", "receive", "收到"))
        self.assertEqual(cards[0]["kind"], "mistake")
        self.assertNotIn("example", cards[0])
        self.assertEqual(page.evaluate("state.stats.newVocab"), 1)
        self.assertNotIn("PRIVATE_CONTEXT", page.evaluate("JSON.stringify(localStorage)"))
        page.evaluate("vocabBook.add({word:'notice',cn:'通知'})")
        page.get_by_text("去练对话错词").click()
        expect(page.locator("#vocabFilter")).to_have_value("dialogue")
        page.select_option("#vocabFilter", "mistake")
        expect(page.locator("#vocabList .vb-word")).to_have_count(0)
        page.select_option("#vocabFilter", "dialogue")
        expect(page.locator("#vocabList .vb-word")).to_contain_text("对话拼写")
        expect(page.locator("#vocabList .vb-word")).to_contain_text("薄弱词")
        expect(page.locator("#vocabQuiz")).to_have_text("对话错词测验")
        page.fill("#vocabSearch", "notice")
        expect(page.locator("#vocabQuiz")).to_be_disabled()
        page.fill("#vocabSearch", "")
        page.click("#vocabQuiz")
        expect(page.locator("#vocabProgress")).to_contain_text("1 / 1")
        expect(page.locator("#vocabPrompt")).to_have_text("recieve")
        page.fill("#vocabSpelling", "receive")
        page.press("#vocabSpelling", "Enter")
        expect(page.locator("#vocabVerdict")).to_have_text("答对了")
        page.click("#vocabNext")
        trained = page.evaluate("learningData.read().vocab")
        self.assertEqual(trained[0]["memory"]["correct"], 1)
        self.navigate("chat")
        page.click("#eqEnter")
        self.send("I didn't recieve your message.")
        expect(page.locator("#chatBody .eq-proof").last).to_contain_text("已在词汇本")
        self.assertEqual(page.evaluate("learningData.read().vocab"), trained)
        self.assertEqual(page.evaluate("state.stats.newVocab"), 2)
        self.assertEqual(page.evaluate("state.stats.chats"), 2)
        self.assertFalse(page.evaluate("state.stats.analyses || 0"))

    def test_optional_collection_free_mode_and_failed_storage(self):
        page = self.page
        self.pick()
        expect(page.locator("#eqAutoSpelling")).to_be_checked()
        page.uncheck("#eqAutoSpelling")
        page.click("#eqStart")
        self.send("I dont know my freind's plan for tomorow.")
        expect(page.locator(".eq-fixed")).to_contain_text("tomorrow")
        self.assertEqual(page.evaluate("state.vocab"), [])
        page.locator("#chatBody .eq-proof summary").click()
        page.get_by_text("收录 tomorrow").click()
        self.assertEqual(page.evaluate("state.vocab.map(c=>c.word)"), ["tomorrow"])
        page.click("#eqBack")
        self.pick()
        expect(page.locator("#eqAutoSpelling")).not_to_be_checked()
        page.check("#eqAutoSpelling")
        page.click("#eqStart")
        page.select_option("#correctionMode", "free")
        self.send("I am not want to figth.")
        expect(page.locator("#chatBody .eq-proof")).to_have_count(0)
        expect(page.locator("#eqCoach .eq-chinese")).to_be_visible()
        page.select_option("#correctionMode", "gentle")
        page.evaluate("""() => {
          const write = Storage.prototype.setItem;
          Storage.prototype.setItem = function(key,value) {
            if (key === 'lf_vocab') {
              Storage.prototype.setItem = write;
              throw new DOMException('Quota exceeded','QuotaExceededError');
            }
            return write.call(this,key,value);
          };
        }""")
        self.send("I don't want to figth.")
        expect(page.locator("#chatBody .eq-proof")).to_contain_text("收词失败")
        expect(page.locator(".msg.ai")).to_have_count(3)
        self.assertEqual(page.evaluate("state.stats.newVocab"), 1)
        page.locator("#chatBody .eq-proof summary").click()
        page.get_by_text("收录 fight").click()
        self.assertEqual(page.evaluate("state.vocab.map(c=>c.word)"), ["tomorrow", "fight"])
        self.assertEqual(page.evaluate("state.stats.newVocab"), 2)

    def test_model_issues_verified_bilingual_rewrite_and_private_metadata(self):
        page = self.page
        sent = "I can't come in. My colleage can help."
        good = {"type": "spelling", "original": "colleage", "suggestion": "colleague",
                "meaning": "同事", "explanation": "PRIVATE_REASON 少了字母 u。"}
        turn = dict(ai_turn(), issues=[
            good, good, {**good, "original": "handof", "suggestion": "handoff"},
            {**good, "original": "help", "suggestion": "cooperate"},
            {**good, "original": "in", "suggestion": "<script>"},
            {**good, "original": "can", "suggestion": "can't"},
            {**good, "type": "grammar", "original": "My colleage", "suggestion": "I"},
            {"type": "constructor"}, None,
        ], betterZh="周六我来不了，不过周五前我可以把笔记交接好。", toneNote="这里用「不过」转到能做的事。")
        review = dict(turn, summary="总结", turn=1, strategy="说清界限",
                      betterZh="我没法到场，周五之前可以交接好笔记。", next_step="核实时间")
        calls = self.configure(turn, turn, review)
        self.start()
        self.send(sent)
        self.assertEqual(len(calls), 1)
        system = calls[0].post_data_json["messages"][0]["content"]
        for key in ["issues", "betterZh", "toneNote", "learner", "non-overlapping"]:
            self.assertIn(key, system)
        expect(page.locator("#chatBody .eq-fixed")).to_have_text("I can't come in. My colleague can help.")
        expect(page.locator("#chatBody .eq-edit")).to_have_count(1)
        expect(page.locator("#eqCoach .eq-chinese")).to_have_text(turn["betterZh"])
        expect(page.locator("#eqCoach .eq-tone")).to_have_text(turn["toneNote"])
        expect(page.locator(".msg.ai").last).to_contain_text("我们可以确认交接时间吗")
        self.assertEqual(page.evaluate("state.vocab.map(c=>[c.word,c.original,c.cn])"), [["colleague", "colleage", "同事"]])
        page.select_option("#correctionMode", "free")
        self.send("I can't come in. Another colleage can help tomorow.")
        expect(page.locator("#chatBody .eq-proof")).to_have_count(1)
        page.select_option("#eqTurn", "0")
        expect(page.locator("#eqCoach .eq-chinese")).to_have_text(turn["betterZh"])
        page.click("#eqReview")
        page.click("#eqAIReview")
        expect(page.locator("#eqDialog .eq-chinese")).to_have_text(review["betterZh"])
        expect(page.locator("#eqDialog .eq-fixed")).to_contain_text("My colleague")
        self.assertEqual(len(calls), 3)
        for request in calls[1:]:
            payload = request.post_data_json["messages"][-1]["content"]
            self.assertNotIn("PRIVATE_REASON", payload)
            self.assertNotIn("betterZh", payload)
            self.assertNotIn("proof", payload)
            self.assertNotIn("My colleague", payload)
        for content in ["PRIVATE_REASON", "My colleage", "我没法到场", "Another colleage", "周六我来不了"]:
            self.assertNotIn(content, page.evaluate("JSON.stringify(localStorage)"))
        self.assertEqual(page.evaluate("state.vocab.length"), 1)

    def test_incomplete_model_gets_chinese_only_on_request_and_for_the_right_line(self):
        page = self.page
        older = dict(ai_turn(), betterZh="我们可以确认交接时间吗？")
        zh = "我没法到场，周五之前可以把笔记交接好。"
        calls = self.configure(older, {"betterZh": "Only English"}, {"betterZh": zh, "toneNote": "说明能做的部分。"})
        self.start()
        self.send("I can't come in. PRIVATE_DETAILS")
        sample = page.locator("#eqCoach .eq-sample")
        expect(sample).not_to_contain_text("我们可以确认交接时间吗")
        expect(sample.locator(".eq-chinese")).to_have_count(0)
        expect(sample).to_contain_text("另算一次请求")
        self.assertEqual(len(calls), 1)
        sample.get_by_text("补充中文说法").click()
        expect(sample).to_contain_text("未收到有效的中文说法")
        sample.get_by_text("补充中文说法").click()
        expect(sample.locator(".eq-chinese")).to_have_text(zh)
        self.assertEqual(len(calls), 3)
        for call in calls[1:]:
            payload = json.loads(call.post_data_json["messages"][-1]["content"])
            self.assertEqual(payload, {"learner": "员工", "listener": ["主管"], "better": older["better"]})
            self.assertNotIn("PRIVATE_DETAILS", call.post_data)
        self.complete()
        expect(page.locator("#eqDialog .eq-chinese")).to_have_text(zh)
        self.assertNotIn(zh, page.evaluate("JSON.stringify(localStorage)"))

    def test_model_proofs_scope_boundaries_no_overcollection_or_false_scores(self):
        page = self.page
        def issue(original, suggestion, kind="spelling"):
            return dict(type=kind, original=original, suggestion=suggestion, explanation="测试说明", meaning="检查")
        turn = dict(ai_turn("Not from this turn"), betterZh="我没法到场，不过可以提前交接。", issues=[
            issue("frend", "friend"), issue("recieve", "receive"), issue("storie", "stories"),
            issue("can", "could"), issue("hope", "Hope"), issue("Mika", "Mira"),
            issue("plan", "plan B"), issue("it", "IT"), issue("X", "Y"),
            issue("Can I", "Could I", "usage"), issue("I is", "I am", "grammar"),
            issue("figth", "fight"), issue("Can", "Can!", "spelling")])
        failed = self.configure(503, turn)
        self.start()
        text = ("Can I plan it, Mika? I is here. I hope you can check stories. "
                "frend@example.com https://a.b/recieve @figth #tomorow id_freind")
        self.send(text)
        self.assertEqual(page.evaluate("state.vocab"), [])
        expect(page.locator("#chatInput")).to_have_value(text)
        page.locator("#chatStatus").get_by_text("重试", exact=True).click()
        expect(page.locator("#eqCoach")).to_contain_text("引文未通过核对")
        expect(page.locator("#eqCoach .eq-chinese")).to_have_text(turn["betterZh"])
        expect(page.locator("#chatBody .eq-fixed")).to_contain_text("Could I plan it")
        expect(page.locator("#chatBody .eq-fixed")).to_contain_text("I am here")
        self.assertEqual(page.evaluate("state.vocab"), [])
        self.complete()
        self.assertEqual(self.data()["logs"][0]["levels"], [None, None])
        self.assertEqual(len(failed), 2)

    def test_mobile_proof_bilingual_swap_and_no_horizontal_overflow(self):
        page = self.page
        for width, height in [(320, 568), (390, 844)]:
            with self.subTest(width=width):
                page.set_viewport_size({"width": width, "height": height})
                self.start("work-reject", mode="swap")
                self.send("I dont want to change the plan for tomorow.")
                page.click("#eqShowNotes")
                expect(page.locator("#eqCoach .eq-chinese")).to_contain_text("周一的演示")
                page.locator("#eqCoach").get_by_text("对照原句", exact=False).click()
                expect(page.locator("#eqDialog .eq-fixed")).to_have_text("I don't want to change the plan for tomorrow.")
                for selector in ["html", "#eqDialog", "#eqDialog .eq-proof", "#eqCoach", "#eqCoach .eq-chinese"]:
                    self.assertTrue(page.locator(selector).evaluate("el=> el.scrollWidth<=el.clientWidth+1"))
                page.click("#eqClose")
                page.click("#eqShowChat")
                page.click("#eqBack")

    def test_local_proof_distinguishes_context_and_never_learns_from_partner(self):
        page = self.page
        self.pick("love-fight")
        page.get_by_text("编辑背景与角色", exact=True).click()
        page.fill("#eqOpening", "Will you be here tomorow, my freind?")
        page.click("#eqStart")
        for line in ("What's exciting about the new role?", "I don't drink tea, but I like coffee too.",
                     "I'm not like him. I understand you.", "Don't worry, I can bring one too."):
            with self.subTest(line=line):
                self.send(line)
                expect(page.locator("#eqCoach")).to_contain_text("本地规则没有发现明显的英文错误")
                expect(page.locator("#chatBody .eq-proof")).to_have_count(0)
        self.send("I'm exciting about the meeting.Thanks for listening.")
        expect(page.locator("#chatBody .eq-fixed")).to_have_text(
            "I'm excited about the meeting. Thanks for listening.")
        self.assertEqual(page.evaluate("state.vocab"), [])
        self.assertEqual(page.evaluate("""[
          demoAnalysis("I'm exciting about the trip.").polished,
          demoAnalysis("What's exciting about the trip?").polished]"""),
                         ["I'm excited about the trip.", "What's exciting about the trip?"])

    def test_bilingual_examples_keep_english_audio_and_localization_stops_on_model_change(self):
        page = self.page
        page.add_init_script(FAKE_SPEECH)
        page.reload()
        calls = self.configure(ai_turn())
        self.start()
        self.send("I can't come in tomorow.")
        page.locator("#chatBody .eq-proof").get_by_text("听校对版").click()
        self.assertEqual(page.evaluate("readings.at(-1).text"), "I can't come in tomorrow.")
        page.locator("#eqCoach .eq-sample").get_by_text("听示范").click()
        self.assertEqual(page.evaluate("readings.at(-1).text"), ai_turn()["better"])
        page.click("#openSettings")
        page.select_option("#cfgProvider", "custom")
        page.fill("#cfgBase", "http://localhost/v1")
        page.click("#configForm button.primary")
        later = []
        page.on("request", lambda req: later.append(req.url))
        page.get_by_text("补充中文说法").click()
        expect(page.locator("#eqCoach")).to_contain_text("模型设置已变化")
        self.assertEqual(later, [])
        self.assertEqual(len(calls), 1)
