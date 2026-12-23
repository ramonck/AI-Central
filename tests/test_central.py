"""Run with: python3 -m unittest discover tests"""
import http.client
import json
import os
import sys
import tempfile
import threading
import time
import unittest
from datetime import datetime
from http.server import ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMP = tempfile.TemporaryDirectory()
os.environ["CENTRAL_DB"] = str(Path(TEMP.name) / "test.db")
sys.path[:0] = [str(ROOT / "server"), str(ROOT / "computer")]
import central as c  # noqa: E402
import worker as w  # noqa: E402

PROJECTS = [{"name": "site", "edit": True}, {"name": "notes", "edit": False},
            {"name": "shared", "edit": True, "share": True}]


class Base(unittest.TestCase):
    def setUp(self):
        c.open_db()
        for table in ("tasks", "ais", "schedules", "tokens", "computers", "settings", "spending", "providers"):
            c.sql("DELETE FROM " + table)
        c.db.close()
        c.open_db()
        c.sessions.clear()
        c.bad_logins.clear()

    def tearDown(self):
        c.db.close()

    def connect(self, vias=("claude", "codex")):
        return c.next_task("pc", PROJECTS, list(vias))

    def openrouter(self):
        c.sql("INSERT OR REPLACE INTO providers VALUES('openrouter','http://127.0.0.1:1/','key')")
        c.save_ai("Cheap", "x/mini", ["text"], "simple", 1)
        c.save_ai("Strong", "x/max", ["text"], "hard", 1)

    def task(self, task_id):
        return c.find_task(task_id)

    def refused(self, code, f, *a, **k):
        with self.assertRaises(c.Refused) as e:
            f(*a, **k)
        self.assertEqual(e.exception.code, code)


class Orchestrator(Base):
    def test_level_and_model(self):
        self.connect()
        self.assertEqual(c.explain(c.plan(None, "text", "Resuma este texto"))["ai"]["model"], "haiku")
        self.assertEqual(c.explain(c.plan(None, "text", "Design the architecture"))["ai"]["model"], "opus")
        self.assertEqual(c.plan(None, "text", "Design the architecture", level="simple")["level"], "simple")

    def test_subscription_comes_first(self):
        self.connect()
        self.openrouter()
        self.assertEqual(c.plan(None, "text", "x")["ai"], "Claude")
        self.assertEqual(c.plan(None, "text", "x", review=True)["reviewer"], "ChatGPT")

    def test_openrouter_picks_cheapest_that_is_enough(self):
        self.openrouter()
        self.assertEqual(c.plan(None, "text", "x", level="simple")["ai"], "Cheap")
        self.assertEqual(c.plan(None, "text", "x", level="medium")["ai"], "Strong")

    def test_quota_falls_back_and_project_waits(self):
        self.connect()
        self.openrouter()
        a, _ = c.create_task("Summarize this")
        self.assertEqual(self.connect()["id"], a)
        c.report("pc", a, "no_quota", resets=time.time() + 900)
        self.assertEqual(self.task(a)["ai"], "ChatGPT")
        self.connect()
        c.report("pc", a, "no_quota")
        self.assertEqual(self.task(a)["ai"], "Cheap")
        b, p = c.create_task("look", project="site")
        self.assertEqual(p["ai"], "Claude")
        self.assertIsNone(self.connect())

    def test_offline_waits_before_paying(self):
        self.connect()
        self.openrouter()
        c.sql("UPDATE computers SET beat=1")
        a, p = c.create_task("Summarize this")
        self.assertEqual(p["ai"], "Claude")
        self.assertEqual(c.plan(None, "text", "Summarize", urgent=True)["ai"], "Cheap")
        c.sql("UPDATE tasks SET created=created-?", c.WAIT + 1)
        c.reassess()
        self.assertEqual(self.task(a)["ai"], "Cheap")

    def test_cap_blocks_paid(self):
        self.openrouter()
        c.sql("INSERT INTO spending VALUES(?,5)", c.month())
        self.refused("no_ai_ready", c.plan, None, "text", "x")

    def test_escalation_and_review(self):
        self.connect()
        a, _ = c.create_task("do", level="simple", review=True)
        self.assertEqual(self.connect()["model"], "haiku")
        c.report("pc", a, "escalate")
        self.assertEqual(self.connect()["model"], "sonnet")
        c.report("pc", a, "done", "work", 10)
        t = self.connect()
        self.assertEqual(t["via"], "codex")
        self.assertIn("work", t["prompt"])
        c.report("pc", a, "failed", "oops", 5)
        t = self.task(a)
        self.assertEqual((t["status"], t["tokens"]), ("done", 15))
        self.assertIn("work", t["result"])

    def test_disabled_ai(self):
        self.connect()
        c.enable_ai("Claude", False)
        self.assertEqual(c.plan(None, "text", "x")["ai"], "ChatGPT")
        self.refused("ai_disabled", c.plan, None, "text", "x", "Claude")
        self.refused("no_project_ai", c.plan, "site", "text", "x")


class AnySingleAi(Base):
    """No AI is mandatory: each one alone must be enough."""

    def only(self, via):
        self.connect((via,))
        for project in (None, "shared"):
            a, p = c.create_task("look at the code", project=project)
            self.assertIsNone(p["reviewer"])
            t = self.connect((via,))
            self.assertEqual((t["id"], t["via"], t["project"]), (a, via, project))
            c.report("pc", a, "done", "ok")
            self.assertEqual(self.task(a)["status"], "done")
        self.refused("no_reviewer", c.plan, None, "text", "x", review=True)

    def test_only_claude(self):
        self.only("claude")

    def test_only_chatgpt(self):
        self.only("codex")
        self.refused("no_project_ai", c.create_task, "x", project="site")
        self.refused("no_project_ai", c.create_task, "x", project="shared", edit=True)

    def with_api(self, answer):
        old = c.ask_api
        self.addCleanup(setattr, c, "ask_api", old)
        c.ask_api = answer
        c.sql("INSERT INTO providers VALUES('gemini','https://example.com/','k')")

    def test_only_api_without_any_computer(self):
        self.with_api(lambda name, prompt: ("answer by " + name, 0.01, 9))
        c.save_ai("Gemini", "flash", ["text"], "simple", 1, "gemini")
        a, p = c.create_task("hard thing", level="hard")
        self.assertTrue(c.work_api())
        self.assertEqual(self.task(a)["result"], "answer by Gemini")

    def test_api_reads_shared_project(self):
        seen = []
        self.with_api(lambda name, prompt: (seen.append(prompt) or "ok", 0, 1))
        c.save_ai("Gemini", "flash", ["text"], "simple", 1, "gemini")
        self.connect(())
        a, _ = c.create_task("look", project="shared")
        self.assertFalse(c.work_api())
        self.assertTrue(self.connect(())["gather"])
        c.report("pc", a, "gathered", "FILES")
        self.assertTrue(c.work_api())
        self.assertIn("FILES", seen[0])
        self.assertEqual(self.task(a)["status"], "done")

    def test_next_ai_takes_over(self):
        def answer(name, prompt):
            if name == "A":
                raise c.Unavailable("api", "A: limit reached.")
            return "by " + name, 0, 1
        self.with_api(answer)
        c.save_ai("A", "a", ["text"], "simple", 1, "gemini")
        a, _ = c.create_task("x")
        c.work_api()
        self.assertEqual(self.task(a)["status"], "failed")  # alone: says why
        c.enable_ai("A", True)
        c.save_ai("B", "b", ["text"], "hard", 9, "gemini")
        a, p = c.create_task("x", level="simple")
        self.assertEqual(p["ai"], "A")
        c.work_api()
        c.work_api()
        self.assertEqual(self.task(a)["result"], "by B")

    def test_free_api_beats_paid(self):
        self.openrouter()
        c.save_ai("Local", "llama", ["text"], "simple", 9, "openrouter", paid=False)
        self.assertEqual(c.plan(None, "text", "x", level="hard")["ai"], "Local")


class Tasks(Base):
    def test_checks(self):
        self.connect()
        self.refused("no_project", c.create_task, "x", project="../etc")
        self.refused("read_only", c.create_task, "x", project="notes", edit=True)
        self.refused("needs_project", c.create_task, "x", edit=True)
        self.refused("no_prompt", c.create_task, " ")

    def test_follow_up_context_is_capped(self):
        self.connect()
        a, _ = c.create_task("first")
        self.connect()
        c.report("pc", a, "done", "z" * 50_000)
        c.create_task("second", parent=a)
        prompt = self.connect()["prompt"]
        self.assertTrue(prompt.endswith("second"))
        self.assertLess(len(prompt), 7000)

    def test_other_computer_cannot_report(self):
        self.connect()
        a, _ = c.create_task("x")
        self.connect()
        c.report("other", a, "done", "fake")
        self.assertEqual(self.task(a)["status"], "running")

    def test_schedule_runs_once(self):
        self.connect()
        at = datetime(2026, 1, 7, 8, 0, tzinfo=c.TZ).timestamp()  # a Wednesday
        day = lambda *a: datetime.fromtimestamp(c.next_run(*a, at), c.TZ).strftime("%a %d %H:%M")
        self.assertEqual(day("daily", None, "08:00"), "Thu 08 08:00")
        self.assertEqual(day("weekly", "wednesday", "07:00"), "Wed 14 07:00")
        self.assertEqual(day("weekly", "monday", "08:00"), "Mon 12 08:00")
        c.create_schedule("report", "weekly", "08:00", "monday")
        c.sql("UPDATE schedules SET next=1")
        c.run_schedules()
        c.run_schedules()
        self.assertEqual(len(c.sql("SELECT * FROM tasks")), 1)
        self.refused("bad_schedule", c.create_schedule, "x", "daily", "25:00")


class Http(Base):
    def setUp(self):
        super().setUp()
        salt = "00" * 16
        c.sql("INSERT INTO settings VALUES('password',?)", f"{salt}:{c.hash_password('a long password', salt)}")
        for name, kind in (("pc", "computer"), ("muse", "connector")):
            c.sql("INSERT INTO tokens VALUES(?,?,?)", name, kind, c.digest(name + "-token"))
        self.servers = [ThreadingHTTPServer(("127.0.0.1", 0), h) for h in (c.ConnectorHandler, c.WebHandler)]
        for s in self.servers:
            s.daemon_threads = True
            threading.Thread(target=s.serve_forever, daemon=True).start()
        self.connector, self.web = (s.server_address[1] for s in self.servers)

    def tearDown(self):
        for s in self.servers:
            s.shutdown()
            s.server_close()
        super().tearDown()

    def call(self, port, method, path, body=None, **headers):
        k = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        k.request(method, path, None if body is None else json.dumps(body), {a.replace("_", "-"): b for a, b in headers.items()})
        r = k.getresponse()
        data = r.read()
        k.close()
        return r.status, data, r.getheader("Set-Cookie")

    def page(self):
        return {"X_Central": "1", "Origin": f"http://127.0.0.1:{self.web}"}

    def test_ports_are_separate(self):
        for path in ("/", "/api/state", "/worker/next"):
            self.assertEqual(self.call(self.connector, "GET", path)[0], 404)
        self.assertEqual(self.call(self.connector, "POST", "/mcp", {})[0], 401)
        self.assertEqual(self.call(self.connector, "POST", "/mcp", {}, Authorization="Bearer pc-token")[0], 401)
        self.assertEqual(self.call(self.web, "POST", "/worker/next", {}, Authorization="Bearer muse-token")[0], 401)
        self.assertEqual(self.call(self.connector, "POST", "/mcp", {}, Authorization="Bearer muse-token", Origin="https://bad.example")[0], 403)

    def test_web_login(self):
        self.assertEqual(self.call(self.web, "GET", "/api/state")[0], 401)
        good = {"password": "a long password"}
        self.assertEqual(self.call(self.web, "POST", "/api/login", good, X_Central="1", Origin="https://bad.example")[0], 403)
        status, _, cookie = self.call(self.web, "POST", "/api/login", good, **self.page())
        self.assertEqual(status, 200)
        for flag in ("HttpOnly", "Secure", "SameSite=Strict"):
            self.assertIn(flag, cookie)
        self.openrouter()
        c.sql("UPDATE providers SET key='router-secret'")
        status, body, _ = self.call(self.web, "GET", "/api/state", Cookie=cookie.split(";")[0])
        self.assertEqual(status, 200)
        self.assertNotIn(b"router-secret", body)
        codes = [self.call(self.web, "POST", "/api/login", {"password": "x"}, **self.page())[0] for _ in range(9)]
        self.assertEqual(codes, [401] * 8 + [429])

    def test_connector(self):
        self.connect()

        def use(name, /, **a):
            body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": a}}
            r = json.loads(self.call(self.connector, "POST", "/mcp", body, Authorization="Bearer muse-token")[1])["result"]
            return r["content"][0]["text"]
        self.assertIn("Claude (haiku, included)", use("create_task", prompt="Summarize", plan_only=True))
        self.assertIn("Task #", use("create_task", prompt="Summarize"))
        self.assertIn("Scheduled", use("create_task", prompt="x", frequency="daily", hour="08:00"))
        for what in ("tasks", "ais", "schedules"):
            self.assertTrue(use("view", what=what))
        self.assertEqual(use("change", action="disable", name="Claude"), "Done.")
        self.assertLess(len(json.dumps(c.TOOLS)), 2500)


class Worker(unittest.TestCase):
    def test_redact(self):
        text = w.redact("password=hunter2222 sk-abcdefghijklmnopqrstuv https://me:pw@host normal")
        for secret in ("hunter2222", "sk-abc", "me:pw"):
            self.assertNotIn(secret, text)
        self.assertIn("normal", text)

    def test_map_is_capped_relevant_and_skips_secrets(self):
        with tempfile.TemporaryDirectory() as d:
            for i in range(200):
                Path(d, f"module_{i}.py").write_text(f"def thing_{i}(): pass")
            Path(d, "zz_payment.py").write_text("def charge(): pass")
            Path(d, ".env").write_text("X=1")
            m = w.project_map(Path(d), 1000, "fix the payment")
        self.assertLess(len(m), 1100)
        self.assertIn("zz_payment.py: charge", m)
        self.assertNotIn(".env", m)

    def test_excerpts(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as out:
            Path(out, "x.py").write_text("payment OUTSIDE")
            Path(d, "payment.py").write_text("api_key = 'abcdef123456'\ndef charge(): pass")
            Path(d, "other.py").write_text("nothing here")
            Path(d, ".env").write_text("payment=TOPSECRET")
            os.symlink(Path(out, "x.py"), Path(d, "payment_link.py"))
            e = w.excerpts(Path(d), 5000, "fix the payment")
        self.assertIn("def charge", e)
        for bad in ("abcdef123456", "OUTSIDE", "TOPSECRET", "nothing here"):
            self.assertNotIn(bad, e)

    def test_no_terminal(self):
        a = w.claude_command("claude", True, False)
        self.assertNotIn("Bash", a[a.index("--tools") + 1])
        self.assertIn("--restricted", a)
        self.assertIn("shell_tool", w.codex_command("codex", w.CODEX_OFF, "i.md", False, "simple"))


if __name__ == "__main__":
    unittest.main()
