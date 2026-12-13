"""Verify portable records in Chromium against an isolated local sync service."""
import json
import os
import socket
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import uvicorn

import sync_server
from test_ui import BrowserTestCase, expect


class TransferTests(BrowserTestCase):
    password = "test only / 备份专用"

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.db = Path(tmp.name) / "test.sqlite"

        # Real loopback origins give Chromium a valid address space for cross-port CORS.
        # Only the application file is served. The temporary database is outside this origin.
        class Frontend(BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(Path(__file__).with_name("linguaflow.html").read_bytes())

            def log_message(self, *args):
                pass

        web = ThreadingHTTPServer(("127.0.0.1", 0), Frontend)
        cls.addClassCleanup(web.server_close)
        threading.Thread(target=web.serve_forever, daemon=True).start()
        cls.addClassCleanup(web.shutdown)
        cls.site = f"http://127.0.0.1:{web.server_port}"
        with patch.dict(os.environ, LF_SYNC_DB=str(cls.db), LF_SYNC_INVITE="test-invite",
                        LF_SYNC_ALLOWED_ORIGINS=cls.site):
            app = sync_server.create_app()
        sock = socket.socket()
        cls.addClassCleanup(sock.close)
        sock.bind(("127.0.0.1", 0))
        cls.url = f"http://127.0.0.1:{sock.getsockname()[1]}"
        server = uvicorn.Server(uvicorn.Config(app, log_level="error", ws="none"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        cls.addClassCleanup(thread.join, 5)
        cls.addClassCleanup(setattr, server, "should_exit", True)
        deadline = time.monotonic() + 5
        while not server.started:
            if not thread.is_alive() or time.monotonic() > deadline:
                raise RuntimeError("Local test sync server did not start")
            time.sleep(0.02)

    def device(self):
        page = self.browser.new_page(viewport={"width": 320, "height": 680})
        self.addCleanup(page.close)
        page.set_default_timeout(5000)
        page.route("**/*", lambda route: route.abort())
        page.route(self.site + "/**", lambda route: route.continue_())
        page.route(self.url + "/sync/**", lambda route: route.continue_())
        page.goto(self.site + "/linguaflow.html")
        page.on("dialog", lambda dialog: dialog.accept())
        return page

    def setUp(self):
        self.page = self.device()
        self.editor = self.page.locator("#editor")
        self.editor.fill("Take the mountain trail.")
        self.page.evaluate("""() => {
            store.set('cfg', {provider:'mock',private:'API_SETTINGS_DO_NOT_COPY'});
            store.set('writingCoach',{level:'C1',purpose:'work',focus:'accuracy'});
            store.set('history',[{text:'PRIVATE_HISTORY',date:12345}]);
            store.set('eqCoach',{favorites:['family-kid'],scenes:[],plans:[],
                logs:[{id:'u-log',ts:12345,sceneId:'family-kid',skill:'choice',mode:'normal',
                    difficulty:2,turns:1,words:5,retried:false,ai:true,levels:[4,null]}],
                journal:[{id:'u-diary',ts:12345,emotions:{'开心':7},trigger:'PRIVATE_JOURNAL',
                    thought:'',body:'',need:'',alternative:'',action:''}]});
            store.set('stats',{tested:4,correct:3,reviews:6,activityByDay:{'2026-12-05':{tested:4,correct:3}}});
            store.set('vocab',[{word:'mountain',cn:'山',level:2,nextReview:8100000,
                memory:{lastReview:500,interval:8000000,ease:200,weak:1,attempts:6,tested:4,correct:3}}]);
        }""")
        self.page.reload()

    def check_restored(self, page):
        expect(page.locator("#editor")).to_have_value("Take the mountain trail.")
        expect(page.locator("#coachLevel")).to_have_value("C1")
        self.assertEqual(page.evaluate("state.vocab[0].memory.tested"), 4)
        self.assertEqual(page.evaluate("historyEntries[0].text"), "PRIVATE_HISTORY")
        eq = page.evaluate("learningData.read().eqCoach")
        self.assertEqual(eq["journal"][0]["trigger"], "PRIVATE_JOURNAL")
        self.assertEqual(eq["favorites"], ["family-kid"])
        self.assertEqual(eq["logs"][0]["levels"], [4, None])
        self.assertEqual(page.evaluate("state.stats.activityByDay['2026-12-05'].correct"), 3)
        self.assertNotIn(self.password, page.evaluate("JSON.stringify(localStorage)"))

    def test_encrypted_backup_roundtrip_and_wrong_password(self):
        page = self.page
        page.click("#openData")
        page.fill("#filePassword", self.password)
        with page.expect_download() as download:
            page.click("#exportBackup")
        path = download.value.path()
        text = path.read_text()
        self.assertNotIn("PRIVATE_HISTORY", text)
        self.assertNotIn("PRIVATE_JOURNAL", text)
        self.assertNotIn(self.password, text)
        self.assertTrue(json.loads(text)["payload"].startswith("LF1."))
        page.evaluate("localStorage.clear()")
        page.reload()
        page.fill("#editor", "Keep me")
        page.click("#openData")
        page.fill("#filePassword", "wrong password")
        page.set_input_files("#backupFile", path)
        expect(page.locator("#dataStatus")).to_contain_text("解密失败")
        expect(self.editor).to_have_value("Keep me")
        page.fill("#filePassword", self.password)
        with page.expect_event("load"):
            page.set_input_files("#backupFile", path)
        self.check_restored(page)
        self.assertIsNone(page.evaluate("localStorage.getItem('lf_cfg')"))

    def test_password_hides_on_close_and_failed_restore_keeps_all_local_keys(self):
        page = self.page
        page.click("#openData")
        page.fill("#filePassword", self.password)
        page.click("#showBackupPassword")
        expect(page.locator("#filePassword")).to_have_attribute("type", "text")
        page.click("#dataDialog [data-dismiss]")
        expect(page.locator("#filePassword")).to_have_value("")
        expect(page.locator("#filePassword")).to_have_attribute("type", "password")
        self.start_practice(page)
        before = page.evaluate("Object.fromEntries(Object.entries(localStorage))")
        progress = page.evaluate("practiceDB.list()")
        message = page.evaluate("""async () => {
            const data = await learningData.forTransfer(true);
            data.draft = 'uncommitted';
            data.eqProgress[0].snapshot.draft = 'uncommitted dialogue';
            const write = Storage.prototype.setItem;
            let failed = false;
            Storage.prototype.setItem = function (key, value) {
                if (!failed && key === 'lf_history') {
                    failed = true;
                    throw new DOMException('no space', 'QuotaExceededError');
                }
                return write.call(this, key, value);
            };
            try { await learningData.restore(data); }
            catch (error) { return error.message; }
            finally { Storage.prototype.setItem = write; }
        }""")
        self.assertIn("写入失败", message)
        self.assertEqual(page.evaluate("Object.fromEntries(Object.entries(localStorage))"), before)
        self.assertEqual(page.evaluate("practiceDB.list()"), progress)

    def auth(self, page, register=False, username="Reader"):
        page.click("#openData")
        page.click("#cloudTab")
        if register:
            page.click("#cloudMode")
        page.fill("#syncAddress", self.url)
        page.fill("#cloudUsername", username)
        page.fill("#cloudPassword", self.password)
        if register:
            page.fill("#repeatPassword", self.password)
            page.fill("#cloudInvite", "test-invite")
        page.click("#cloudSubmit")
        expect(page.locator("#dataStatus")).to_contain_text("已登录")
        self.assertTrue(page.locator("#dataDialog").evaluate("el => el.scrollWidth <= el.clientWidth"))

    def start_practice(self, page):
        page.click('#nav a[href="#chat"]')
        page.click("#eqEnter")
        page.click('[data-id="love-fight"] .eq-scene-link')
        page.click("#eqStart")
        page.fill("#chatInput", "PRIVATE_CHAT Can we talk tomorow?")
        page.click("#btnSend")
        expect(page.locator("#chatBody .eq-fixed")).to_contain_text("talk tomorrow")
        page.fill("#chatInput", "PRIVATE_DRAFT I can listen.")
        page.click("#eqSave")
        expect(page.locator("#eqProgressStatus")).to_contain_text("已保存")

    def resume_practice(self, page):
        page.goto(self.site + "/linguaflow.html#chat/eq")
        page.click("#eqResume [data-resume]")
        expect(page.locator("#chatBody .msg.user")).to_contain_text("PRIVATE_CHAT")
        expect(page.locator("#chatBody .eq-fixed")).to_contain_text("talk tomorrow")
        expect(page.locator("#chatInput")).to_have_value("PRIVATE_DRAFT I can listen.")
        self.assertEqual(page.evaluate("state.stats.chats"), 1)
        page.click("#btnSend")
        expect(page.locator("#chatBody .msg.user")).to_have_count(2)
        self.assertEqual(page.evaluate("state.stats.chats"), 2)

    def test_optional_practice_file_restore_legacy_snapshot_and_erase(self):
        a, b = self.page, self.device()
        self.start_practice(a)
        a.click("#openData")
        expect(a.locator("#includePractice")).not_to_be_checked()
        a.check("#includePractice")
        a.click("#cloudTab")
        a.click("#fileTab")
        expect(a.locator("#includePractice")).not_to_be_checked()
        a.check("#includePractice")
        a.fill("#filePassword", self.password)
        with a.expect_download() as download:
            a.click("#exportBackup")
        path = download.value.path()
        for marker in ("PRIVATE_CHAT", "PRIVATE_DRAFT", "API_SETTINGS_DO_NOT_COPY"):
            self.assertNotIn(marker, path.read_text())
        b.click("#openData")
        b.fill("#filePassword", self.password)
        with b.expect_event("load"):
            b.set_input_files("#backupFile", path)
        progress = b.evaluate("async () => (await learningData.forTransfer(true)).eqProgress")
        self.assertEqual(len(progress), 1)
        self.assertNotIn("revision", progress[0])
        self.assertNotIn("API_SETTINGS_DO_NOT_COPY", json.dumps(progress))
        # An older snapshot without the optional field must leave device-only conversations alone.
        with b.expect_event("load"):
            b.evaluate("learningData.restore(learningData.read())")
        self.resume_practice(b)
        b.click("#openData")
        b.locator("#dataDialog > details summary").click()
        with b.expect_event("load"):
            b.click("#eraseLocal")
        self.assertFalse(b.evaluate("async () => (await learningData.forTransfer(true)).eqProgress"))

    def test_optional_practice_cloud_resume_on_second_device(self):
        a, b = self.page, self.device()
        self.start_practice(a)
        self.auth(a, register=True, username="Practice")
        a.check("#includePractice")
        with a.expect_request(lambda req: req.method == "PUT") as upload:
            a.click("#pushCloud")
        expect(a.locator("#dataStatus")).to_contain_text("已上传")
        for marker in ("PRIVATE_CHAT", "PRIVATE_DRAFT", "API_SETTINGS_DO_NOT_COPY"):
            self.assertNotIn(marker, upload.value.post_data)
            self.assertNotIn(marker.encode(), self.db.read_bytes())
        self.auth(b, username="Practice")
        with b.expect_event("load"):
            b.click("#pullCloud")
        self.assertIsNone(b.evaluate("localStorage.getItem('lf_cfg')"))
        self.resume_practice(b)

    def test_two_devices_conflict_refresh_restore_clear_and_revoke(self):
        a = self.page
        b = self.device()
        self.start_practice(a)
        self.assertNotIn("PRIVATE_CHAT", a.evaluate("JSON.stringify(learningData.read())"))
        sent = []
        a.on("request", lambda req: sent.append(req.post_data or ""))
        self.auth(a, register=True)
        self.auth(b)
        expect(a.locator("#includePractice")).not_to_be_checked()
        a.click("#pushCloud")
        expect(a.locator("#dataStatus")).to_contain_text("已上传")
        for secret in [self.password, "PRIVATE_HISTORY", "PRIVATE_JOURNAL", "API_SETTINGS_DO_NOT_COPY",
                       "mountain", "PRIVATE_CHAT", "tomorow", "tomorrow"]:
            self.assertNotIn(secret, "".join(sent))
            self.assertNotIn(secret.encode(), self.db.read_bytes())
        self.assertNotIn(self.password, a.evaluate("JSON.stringify(localStorage)"))
        b.click("#pushCloud")
        expect(b.locator("#dataStatus")).to_contain_text("另一台设备")
        expect(b.locator("#pushCloud")).to_be_disabled()
        b.click("#refreshCloud")
        expect(b.locator("#cloudDetails")).to_contain_text("2 张词卡")
        expect(b.locator("#cloudDetails")).to_contain_text("1 篇日记")
        with b.expect_event("load"):
            b.click("#pullCloud")
        self.check_restored(b)
        self.assertFalse(b.evaluate("async () => (await learningData.forTransfer(true)).eqProgress"))
        self.assertEqual(b.evaluate("state.vocab.map(c=>[c.original,c.word,c.pos]).at(-1)"),
                         ["tomorow", "tomorrow", "对话拼写"])
        self.assertNotIn("PRIVATE_CHAT", b.evaluate("JSON.stringify(localStorage)"))
        self.assertIsNone(b.evaluate("localStorage.getItem('lf_cfg')"))
        a.click("#cloudRemoval summary")
        a.click("#clearCloud")
        expect(a.locator("#cloudDetails")).to_contain_text("暂无记录")
        a.click("#signOut")
        expect(a.locator("#dataStatus")).to_contain_text("已退出")
        a.click("#dataDialog [data-dismiss]")
        self.auth(a)
        a.click("#cloudRemoval summary")
        a.fill("#removePassword", self.password)
        a.click("#removeCloudAccount")
        expect(a.locator("#dataStatus")).to_contain_text("已删除")
        expect(a.locator("#cloudAuth")).to_be_visible()

    def test_disallows_insecure_remote_server_and_invalid_import(self):
        page = self.page
        page.click("#openData")
        page.fill("#filePassword", self.password)
        page.set_input_files("#backupFile", {"name":"x.json", "mimeType":"application/json",
                                            "buffer": b'{"version":1,"format":"other"}'})
        expect(page.locator("#dataStatus")).to_contain_text("请选择 LinguaFlow")
        page.click("#cloudTab")
        page.fill("#syncAddress", "http://insecure.invalid")
        page.fill("#cloudUsername", "Reader")
        page.fill("#cloudPassword", self.password)
        page.click("#cloudSubmit")
        expect(page.locator("#dataStatus")).to_contain_text("HTTPS")
        expect(page.locator("#filePassword")).to_have_value("")
        self.check_restored(page)
