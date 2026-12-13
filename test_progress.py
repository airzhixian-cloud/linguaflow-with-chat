"""Exercise saved EQ conversations across real tab closures in one browser profile."""
import json
from pathlib import Path

import test_eq
from test_ui import BrowserTestCase, expect


class ConversationProgressTests(BrowserTestCase):
    # Reuse scene controls and offline model fixtures without inheriting EQ tests.
    pick = test_eq.EQTests.pick
    start = test_eq.EQTests.start
    send = test_eq.EQTests.send
    configure = test_eq.EQTests.configure

    def setUp(self):
        # browser.new_page() owns its context, so closing it would erase the profile.
        self.context = self.browser.new_context(timezone_id="Asia/Shanghai")
        self.addCleanup(self.context.close)
        self.errors = []
        self.posts = []
        self.context.on("request", lambda r: self.posts.append(r.url) if r.method == "POST" else None)
        self.page = self.open_tab()

    def tearDown(self):
        self.assertEqual(self.errors, [])

    def open_tab(self):
        page = self.context.new_page()
        page.set_default_timeout(5000)
        page.on("pageerror", lambda error: self.errors.append(str(error)))
        page.on("dialog", lambda dialog: dialog.accept())
        page.route("**/*", lambda route: route.abort())
        url = "http://localhost/linguaflow.html"
        html = Path(__file__).with_name("linguaflow.html")
        page.route(url + "*", lambda route: route.fulfill(path=html))
        page.goto(url + "#chat/eq")
        expect(page.locator("#eqGrid .eq-scene")).to_have_count(18)
        return page

    def reopen(self):
        self.page.close()
        self.page = self.open_tab()
        return self.page

    def saved(self):
        expect(self.page.locator("#eqProgressStatus")).to_contain_text("已保存")

    def records(self):
        return self.page.evaluate("practiceDB.list()")

    def test_resume_three_turns_and_unsent_draft_then_send_fourth_once(self):
        page = self.page
        self.pick("love-fight")
        expect(page.locator("#eqAutoSave")).to_be_checked()
        page.click("#eqStart")
        self.send("I am not want to figth,too.")
        sample = page.locator("#eqCoach .eq-chinese").inner_text()
        self.assertIn("我懂", sample)
        self.send("Of course. I'll listen.")
        self.send("I'm sorry I interrupted you.")
        original = page.locator("#chatBody .msg").all_text_contents()
        progress = page.evaluate("[state.stats, state.vocab]")
        self.assertEqual(progress[0]["chats"], 3)
        self.assertEqual([card["word"] for card in progress[1]], ["fight"])
        self.saved()

        # Leave without blur, manual save or review, immediately after typing.
        draft = "Can I ask you one more question? 我想确认"
        page.fill("#chatInput", draft)
        page = self.reopen()
        page.click("#eqResume [data-resume]")
        expect(page.locator("#eqInfo")).to_contain_text("伴侣冷战后破冰")
        expect(page.locator("#chatInput")).to_have_value(draft)
        self.assertEqual(page.locator("#chatBody .msg").all_text_contents(), original)
        expect(page.locator("#chatBody .eq-fixed").first).to_have_text("I don't want to fight either.")
        page.select_option("#eqTurn", "0")
        expect(page.locator("#eqCoach .eq-chinese")).to_have_text(sample)
        expect(page.locator("#eqCoach .eq-tone")).to_contain_text("I hear you")
        self.assertEqual(page.evaluate("[state.stats, state.vocab]"), progress)
        self.assertEqual(page.evaluate("learningData.read().eqCoach.logs"), [])
        page.click("#btnSend")
        expect(page.locator(".msg.user")).to_have_count(4)
        expect(page.locator(".msg.user").last).to_contain_text(draft)
        expect(page.locator("#eqTurn")).to_have_value("3")
        self.assertEqual(page.evaluate("[state.stats.chats, state.stats.newVocab]"), [4, 1])
        self.assertEqual(self.posts, [])

    def test_pick_earlier_practice_and_resume_with_other_draft_intact(self):
        self.start("love-fight")
        self.send("Would you like to talk about it?")
        self.page.fill("#chatInput", "I will listen.")
        self.saved()
        self.page.click("#eqBack")
        self.start()
        self.page.fill("#chatInput", "I need some time.")
        self.saved()
        page = self.reopen()
        expect(page.locator("#eqResume")).to_contain_text("拒绝老板的额外加班")
        page.click("#eqHistory")
        rows = page.locator("#eqArchiveList .eq-history-row")
        expect(rows).to_have_count(2)
        rows.filter(has_text="伴侣冷战后破冰").locator("[data-resume]").click()
        expect(page.locator("#chatInput")).to_have_value("I will listen.")
        page.click("#btnSend")
        self.saved()
        page = self.reopen()
        expect(page.locator("#eqResume")).to_contain_text("伴侣冷战后破冰")
        expect(page.locator("#eqResume")).to_contain_text("2 轮")
        page.click("#eqHistory")
        rows = page.locator("#eqArchiveList .eq-history-row")
        rows.filter(has_text="拒绝老板的额外加班").locator("[data-resume]").click()
        expect(page.locator("#chatInput")).to_have_value("I need some time.")
        self.assertEqual(page.evaluate("state.stats.chats"), 2)

    def test_manual_save_group_draft_only_preserves_recipient(self):
        page = self.page
        self.pick(mode="group")
        page.uncheck("#eqAutoSave")
        page.click("#eqStart")
        page.select_option("#eqTo", "other")
        page.fill("#chatInput", "Do you need help?")
        self.assertEqual(self.records(), [])
        page.click("#eqSave")
        self.saved()
        page = self.reopen()
        page.click("#eqHistory")
        page.click("#eqDialog [data-resume]")
        expect(page.locator("#eqTo")).to_have_value("other")
        expect(page.locator("#chatInput")).to_have_value("Do you need help?")
        expect(page.locator(".msg.user")).to_have_count(0)
        page.click("#btnSend")
        expect(page.locator(".msg.user")).to_contain_text("我 → 项目负责人")
        expect(page.locator(".msg.ai").last).to_contain_text("项目负责人")
        self.assertEqual(page.evaluate("state.stats.chats"), 1)

    def test_completed_history_is_read_only_and_deletion_survives_reopen(self):
        self.start()
        self.send("I cant come in on Saturday.")
        page = self.page
        page.click("#eqReview")
        page.fill("#eqReflection0", "PRIVATE_REFLECTION")
        page.click("#eqComplete")
        expect(page.locator("#eqRetry")).to_be_visible()
        expect(page.locator("#eqReviewSave")).to_contain_text("已保存")
        logs = page.evaluate("learningData.read().eqCoach.logs")
        self.assertEqual(len(logs), 1)
        page = self.reopen()
        page.click("#eqHistory")
        row = page.locator("#eqDialog [data-resume]")
        expect(row).to_have_text("查看复盘")
        self.assertNotIn("PRIVATE_REFLECTION", str(self.records()))
        expect(page.locator("#eqResume [data-resume]")).to_have_count(0)
        row.click()
        expect(page.locator("#eqRetry")).to_be_visible()
        expect(page.locator("#eqDialog")).not_to_contain_text("PRIVATE_REFLECTION")
        expect(page.locator("#eqDialog .eq-fixed")).to_contain_text("I can't come in")
        page.click("#eqClose")
        expect(page.locator("#chatForm")).to_be_hidden()
        expect(page.locator("#eqReview")).to_have_text("查看复盘")
        self.assertEqual(page.evaluate("learningData.read().eqCoach.logs"), logs)
        page.click("#eqBack")
        page.click("#eqHistory")
        page.click("#eqDialog [data-delete-progress]")
        expect(page.locator("#eqDialog")).to_contain_text("还没有保存的对话")
        expect(page.locator("#eqDialog [data-resume]")).to_have_count(0)
        page = self.reopen()
        page.click("#eqHistory")
        expect(page.locator("#eqDialog [data-resume]")).to_have_count(0)
        self.assertEqual(self.records(), [])

    def test_private_practice_has_no_restorable_conversation(self):
        self.pick()
        self.page.uncheck("#eqAutoSave")
        self.page.click("#eqStart")
        self.send("PRIVATE_TURN I cannot make it.")
        self.page.fill("#chatInput", "PRIVATE_DRAFT")
        page = self.reopen()
        page.click("#eqHistory")
        expect(page.locator("#eqResume [data-resume]")).to_have_count(0)
        expect(page.locator("#eqDialog [data-resume]")).to_have_count(0)
        self.assertNotIn("PRIVATE_", page.evaluate("JSON.stringify(localStorage)"))
        self.assertEqual(self.records(), [])

    def test_failed_update_keeps_last_good_copy_and_manual_save_retries(self):
        self.start()
        self.send("I need a break.")
        self.saved()
        before = self.records()
        page = self.page
        page.evaluate("""() => {
            const write = IDBObjectStore.prototype.put;
            IDBObjectStore.prototype.put = function(...args) {
                if (this.name === 'sessions') throw new DOMException('No space', 'QuotaExceededError');
                return write.apply(this, args);
            };
            window.allowWrites = () => { IDBObjectStore.prototype.put = write; };
        }""")
        draft = "Is Friday okay?"
        page.fill("#chatInput", draft)
        expect(page.locator("#eqProgressStatus")).to_have_attribute("data-state", "error")
        self.assertEqual(self.records(), before)
        expect(page.locator("#chatInput")).to_have_value(draft)
        page.evaluate("allowWrites()")
        page.click("#eqSave")
        self.saved()
        page = self.reopen()
        page.click("#eqResume [data-resume]")
        expect(page.locator("#chatInput")).to_have_value(draft)
        expect(page.locator(".msg.user")).to_have_count(1)

    def test_stale_tab_cannot_overwrite_newer_progress(self):
        self.start()
        self.send("Could you give me a minute?")
        self.saved()
        older = self.open_tab()
        older.click("#eqResume [data-resume]")
        expect(older.locator("#chatInput")).to_be_visible()
        self.page.fill("#chatInput", "Keep this newer draft.")
        self.page.click("#eqSave")
        self.saved()
        older.fill("#chatInput", "Old tab edits.")
        expect(older.locator("#eqProgressStatus")).to_have_attribute("data-state", "error")
        expect(older.locator("#chatInput")).to_have_value("Old tab edits.")
        older.close()
        page = self.reopen()
        page.click("#eqResume [data-resume]")
        expect(page.locator("#chatInput")).to_have_value("Keep this newer draft.")

    def test_ai_requires_explicit_reconnect_and_preserves_verified_history(self):
        first = dict(test_eq.ai_turn(), betterZh="我没法到场，但可以先把笔记交接好。")
        self.configure(first)
        self.start()
        line = "I can't come in on Saturday."
        self.send(line)
        self.saved()
        page = self.reopen()
        page.click("#eqResume [data-resume]")
        expect(page.locator("#eqReconnect")).to_be_visible()
        expect(page.locator("#btnSend")).to_be_disabled()
        expect(page.locator("#eqCoach .eq-chinese")).to_have_text(first["betterZh"])
        expect(page.locator("#eqCoach")).to_contain_text("4 级")
        self.assertEqual(len(self.posts), 1)
        self.assertNotIn("test-only-no-real-credentials", page.evaluate("JSON.stringify(localStorage)"))
        records = self.records()
        self.assertEqual(len(records), 1)
        for value in ["test-only-no-real-credentials", "api.openai.com", "gpt-6.3-astra", "config"]:
            self.assertNotIn(value, str(records))
        calls = self.configure(test_eq.ai_turn("Friday"))
        page.click("#eqReconnect")
        expect(page.locator("#btnSend")).to_be_enabled()
        self.assertEqual(calls, [])
        self.send("Friday is fine.")
        self.assertEqual(len(calls), 1)
        payload = json.loads(calls[0].post_data_json["messages"][-1]["content"])
        self.assertEqual([m["content"] for m in payload["history"] if m["role"] == "user"], [line])
        self.assertNotIn("notes", str(payload["history"]))
        self.assertNotIn(first["betterZh"], str(payload))
        self.assertEqual(page.evaluate("state.stats.chats"), 2)

    def test_pending_line_and_separate_new_draft_survive_together(self):
        self.configure()
        page = self.page
        page.evaluate("() => { window.callLLM = () => new Promise(() => {}); }")
        self.start()
        page.fill("#chatInput", "Could we reschedule?")
        page.click("#btnSend")
        page.fill("#chatInput", "I am available on Friday.")
        self.saved()
        page = self.reopen()
        page.click("#eqResume [data-resume]")
        expect(page.locator("#chatInput")).to_have_value("I am available on Friday.")
        page.click("#eqInterrupted summary")
        expect(page.locator("#eqInterrupted")).to_contain_text("Could we reschedule?")
        page.click("#eqInterrupted button")
        expect(page.locator("#chatInput")).to_have_value("Could we reschedule?")
        self.saved()
        page = self.reopen()
        page.click("#eqResume [data-resume]")
        expect(page.locator("#chatInput")).to_have_value("Could we reschedule?")
        page.click("#eqInterrupted summary")
        expect(page.locator("#eqInterrupted")).to_contain_text("I am available on Friday.")
        self.assertEqual(self.posts, [])
        self.assertFalse(page.evaluate("state.stats.chats"))

    def test_close_while_waiting_restores_editable_text_without_replay(self):
        self.configure()
        page = self.page
        page.evaluate("() => { window.callLLM = () => new Promise(() => {}); }")
        self.start()
        line = "Can we talk tomorow?"
        page.fill("#chatInput", line)
        page.click("#btnSend")
        expect(page.locator("#btnSend")).to_be_disabled()
        page = self.reopen()
        page.click("#eqResume [data-resume]")
        expect(page.locator("#chatInput")).to_have_value(line)
        expect(page.locator(".msg.user")).to_have_count(0)
        self.assertEqual(page.evaluate("[state.stats.chats || 0, state.vocab.length]"), [0, 0])
        page.click("#eqLocalResume")
        expect(page.locator("#btnSend")).to_be_enabled()
        self.assertEqual(self.posts, [])
        page.click("#btnSend")
        expect(page.locator(".msg.user")).to_have_count(1)
        self.assertEqual(page.evaluate("[state.stats.chats, state.vocab.length]"), [1, 1])
        self.assertEqual(self.posts, [])
