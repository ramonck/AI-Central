"""AIs by API against a fake provider: connecting, keys, cut answers and edits, with no Claude and no ChatGPT."""
import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer

from common import Base, core, tasks, team, workers
import api
import providers

SHARED = [{"name": "shared", "edit": True, "share": True, "patch": True}]


class Fake(BaseHTTPRequestHandler):
    seen, models, reply = [], 200, {}

    def log_message(self, *a):
        pass

    def answer(self, code, data, **headers):
        body = json.dumps(data).encode()
        self.send_response(code)
        for k, v in headers.items():
            self.send_header(k, v)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        Fake.seen.append((self.path, self.headers.get("Authorization")))
        if self.path == "/moved/models":
            return self.answer(302, {}, Location="/v1/models")
        if self.headers.get("Authorization") != "Bearer good-key":
            return self.answer(401, {"error": "bad good-key"})
        self.answer(Fake.models, {"data": [{"id": "models/b"}, {"id": "a"}]})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        Fake.seen.append((self.path, body))
        if self.headers.get("Authorization") != "Bearer good-key":
            return self.answer(401, {})
        if body["model"] == "strict" and len(body) > 2:
            return self.answer(400, {})
        if body["model"] == "missing":
            return self.answer(404, {})
        choice = {"message": {"content": "ok"}, "finish_reason": "stop", **Fake.reply}
        self.answer(200, {"choices": [choice], "usage": {"total_tokens": 7}})


class Providers(Base):
    def setUp(self):
        super().setUp()
        Fake.seen, Fake.models, Fake.reply = [], 200, {}
        self.server = HTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.base = f"http://127.0.0.1:{self.server.server_port}"
        self.old = dict(providers.PRESETS)
        providers.PRESETS["deepseek"] = ("DeepSeek", self.base + "/v1", "", "a")

    def tearDown(self):
        providers.PRESETS.clear()
        providers.PRESETS.update(self.old)
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def deepseek(self, level="hard"):
        self.assertEqual(team.connect_provider("deepseek", " good-key\n"), ["a", "b"])
        team.save_ai("DeepSeek", "a", ["text", "code"], level, 5, "deepseek", True, api.test_api)

    def run_task(self, **reply):
        Fake.reply = reply
        a, _ = tasks.create_task("Summarize this")
        api.work_api()
        return self.task(a)

    def test_only_deepseek(self):
        self.deepseek("simple")
        t = self.run_task()
        self.assertEqual((t["status"], t["result"], t["tokens"], t["cut"]), ("done", "ok", 7, 0))
        body = Fake.seen[-1][1]
        self.assertEqual(body["thinking"], {"type": "disabled"})
        self.assertNotIn(api.ESCALATE, body["messages"][0]["content"])  # nobody stronger to ask for

    def test_bad_keys_and_models(self):
        with self.assertRaises(core.Refused) as e:
            team.connect_provider("deepseek", "wrong-key")
        self.assertEqual(e.exception.code, "api_key")
        self.assertNotIn("good-key", str(e.exception))
        for key in ("", "a b", "x\ny", "ç" * 9):
            self.refused("api_key", team.connect_provider, "deepseek", key)
        self.assertFalse(core.sql("SELECT * FROM providers"))
        self.deepseek()
        self.refused("api_model", team.save_ai, "Other", "missing", ["text"], "hard", 5, "deepseek", True, api.test_api)
        self.assertFalse(core.one("SELECT 1 FROM ais WHERE name='Other'"))
        self.refused("api_key", team.connect_provider, "deepseek", "wrong-key")  # the working key stays
        self.assertEqual(self.run_task()["status"], "done")
        team.remove_provider("deepseek")
        self.assertFalse(core.sql("SELECT * FROM ais WHERE via='api'"))

    def test_address_from_the_page_must_be_public(self):
        for url in ("http://example.com/v1", "https://127.0.0.1/v1", "https://localhost/v1", "https://169.254.169.254/", "https://10.0.0.1/",
                    "https://[::1]/v1", "https://a@8.8.8.8/v1", "https://100.100.100.100/", "file:///etc/passwd", ""):
            self.refused("bad_url", team.connect_provider, "mine", "good-key", url)
        self.assertEqual(providers.public_url("https://8.8.8.8/v1/"), "https://8.8.8.8/v1/chat/completions")

    def test_saved_key_never_goes_to_another_address(self):
        self.deepseek()
        core.sql("INSERT INTO providers VALUES('mine','https://8.8.8.8/v1/chat/completions','good-key')")
        self.refused("api_key", team.connect_provider, "mine", "", "https://9.9.9.9/v1")
        providers.PRESETS["moved"] = ("Moved", self.base + "/moved", "", "")
        Fake.seen = []
        self.assertIsNone(team.connect_provider("moved", "good-key"))
        self.assertEqual([p for p, _ in Fake.seen], ["/moved/models"])  # the redirect was not followed

    def test_without_model_list_and_with_strict_model(self):
        Fake.models = 404
        self.assertIsNone(team.connect_provider("deepseek", "good-key"))
        team.save_ai("Strict", "strict", ["text"], "hard", 5, "deepseek", True, api.test_api)
        self.assertEqual(self.run_task()["status"], "done")

    def test_cut_answer_is_marked(self):
        self.deepseek()
        t = self.run_task(finish_reason="length", message={"content": "x" * 9000 + "END"})
        self.assertEqual((t["status"], t["cut"]), ("done", 1))
        b, _ = tasks.create_task("go on", parent=t["id"])
        self.assertIn("END", self.task(b)["context"])

    def test_empty_answer_fails(self):
        self.deepseek()
        t = self.run_task(finish_reason="length", message={"content": None, "reasoning_content": "hmm"})
        self.assertEqual(t["status"], "failed")
        self.assertIn("limit", t["result"])
        self.assertEqual(self.run_task(message={"content": "<think>a</think>\nb"})["result"], "b")

    def test_a_failure_does_not_block_the_only_ai(self):
        self.deepseek()
        core.sql("UPDATE providers SET key='bad'")
        self.assertEqual(self.run_task()["status"], "failed")
        core.sql("UPDATE providers SET key='good-key'")
        self.assertEqual(self.run_task()["status"], "done")

    def test_escalates_only_to_someone_else(self):
        self.deepseek("simple")
        team.save_ai("Big", "b", ["text"], "hard", 5, "deepseek")
        t = self.run_task(message={"content": api.ESCALATE})
        self.assertIn(api.ESCALATE, Fake.seen[-1][1]["messages"][0]["content"])
        self.assertEqual((t["ai"], t["level"], t["status"]), ("Big", "medium", "queued"))

    def edit(self, text, **reply):
        a, p = tasks.create_task("fix", project="shared", edit=True)
        self.assertEqual(p["ai"], "DeepSeek")
        self.assertTrue(workers.next_task("pc", SHARED, [])["gather"])
        workers.report("pc", a, "gathered", "FILES")
        Fake.reply = {"message": {"content": text}, **reply}
        api.work_api()
        if self.task(a)["stage"] == "review":
            self.assertIsNone(workers.next_task("pc", SHARED, []))  # nothing reaches the files before the check
            Fake.reply = {"message": {"content": "OK"}}
            api.work_api()
        return a

    def test_edits_go_through_the_computer(self):
        workers.next_task("pc", SHARED, [])
        self.deepseek()
        block = "<<<<<<< a.py\nx\n=======\ny\n>>>>>>>\n"
        a = self.edit(block)
        self.assertFalse(api.work_api())  # it is not asked twice
        self.assertIsNone(workers.next_task("other", SHARED, []))
        self.assertIsNone(workers.next_task("pc", [{"name": "shared", "edit": True, "share": False}], []))
        t = workers.next_task("pc", SHARED, [])
        self.assertEqual((t["via"], t["prompt"]), ("apply", block))
        workers.report("pc", a, "done", "Files changed: a.py")
        self.assertEqual(self.task(a)["status"], "done")
        a = self.edit(block, finish_reason="length")
        self.assertEqual(self.task(a)["status"], "failed")  # half of an edit is never applied

    def test_older_worker_gets_no_edits(self):
        workers.next_task("pc", [{"name": "shared", "edit": True, "share": True}], [])
        self.deepseek()
        self.refused("no_project_ai", tasks.create_task, "fix", project="shared", edit=True)


if __name__ == "__main__":
    unittest.main()
