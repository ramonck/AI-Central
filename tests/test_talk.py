"""What the AIs say to each other, what they cost and why a task waits."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from common import Base, PROJECTS
import api
import core
import costs
import team
import workers
from tasks import create_task, find_task
from waiting import waiting


class Talk(Base):
    def said(self, task_id):
        return [(m["sender"], m["receiver"], m["type"]) for m in core.sql("SELECT * FROM messages WHERE task=? ORDER BY id", task_id)]

    def provider(self, usage):
        """A real HTTP provider that reports `usage`."""
        class Fake(BaseHTTPRequestHandler):
            def do_POST(self):
                self.rfile.read(int(self.headers["Content-Length"]))
                body = json.dumps({"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}], "usage": usage}).encode()
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass
        server = ThreadingHTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        core.sql("INSERT OR REPLACE INTO providers(name,url,key) VALUES('deepseek',?,'k')", f"http://127.0.0.1:{server.server_address[1]}/")

    def test_work_then_review(self):
        self.connect()
        a, _ = create_task("do", level="simple", review=True)
        self.connect()
        workers.report("pc", a, "escalate", tokens=5)
        self.connect()
        workers.report("pc", a, "done", "the work", 100)
        self.connect()
        workers.report("pc", a, "done", "looks right", 20)
        self.assertEqual(self.said(a), [("", "*", "ask"), ("*", "Claude", "assign"), ("Claude", "*", "escalate"), ("*", "Claude", "assign"),
                                        ("Claude", "ChatGPT", "review"), ("ChatGPT", "", "verdict")])
        used = {r["ai"]: r["tokens"] for r in costs.costs()["ais"]}
        self.assertEqual(used, {"Claude": 105, "ChatGPT": 20})

    def test_switch_is_told(self):
        self.connect()
        a, _ = create_task("do")
        self.connect()
        workers.report("pc", a, "no_quota")
        self.assertEqual(self.said(a)[2:], [("Claude", "*", "quota"), ("*", "ChatGPT", "switch")])

    def test_price(self):
        for usage, prices, cost in (
                ({"prompt_tokens": 1_000_000, "completion_tokens": 500_000}, (1, 2), 2),  # estimated
                ({"prompt_tokens": 10, "completion_tokens": 10, "cost": 0.25}, (1, 2), 0.25),  # reported wins
                ({"prompt_tokens": 10, "completion_tokens": 10}, (None, None), None)):  # unknown is not zero
            self.provider(usage)
            team.save_ai("DeepSeek", "chat", ["text"], "hard", 1, "deepseek", True, None, *prices)
            self.assertEqual(api.ask_api("DeepSeek", "x")[1], cost)
        self.assertEqual(costs.spent(), 2.25)
        self.assertEqual((costs.costs()["month"]["cost"], costs.costs()["month"]["unpriced"]), (2.25, 1))
        self.refused("bad_price", team.save_ai, "DeepSeek", "chat", ["text"], "hard", 1, "deepseek", True, None, 1, None)

    def test_estimated_cost_reaches_the_cap(self):
        self.provider({"prompt_tokens": 1_000_000, "completion_tokens": 0})
        team.save_ai("DeepSeek", "chat", ["text"], "hard", 1, "deepseek", True, None, 5, 5)
        api.ask_api("DeepSeek", "x")
        self.refused("cap", api.ask_api, "DeepSeek", "x")

    def test_live_tokens(self):
        self.connect()
        a, _ = create_task("do")
        self.connect()
        workers.heartbeat("pc", a, "Read x.py", 1234)
        self.assertEqual(find_task(a)["live"], 1234)
        workers.report("pc", a, "done", "ok", 2000)
        self.assertEqual((find_task(a)["live"], find_task(a)["tokens"]), (0, 2000))


class Waiting(Base):
    def why(self, task_id):
        return (waiting(find_task(task_id)) or {}).get("code")

    def test_computer_off(self):
        self.connect()
        a, _ = create_task("look", project="site")
        self.assertIsNone(self.why(a))
        core.sql("UPDATE computers SET beat=1")
        w = waiting(find_task(a))
        self.assertEqual((w["code"], w["computers"], "then" in w), ("offline", ["pc"], False))

    def test_says_who_takes_over(self):
        self.connect()
        self.openrouter()
        core.sql("UPDATE computers SET beat=1")
        a, _ = create_task("Summarize this")
        w = waiting(find_task(a))
        self.assertEqual((w["code"], w["then"]), ("offline", "Cheap"))
        self.assertGreater(w["until"], time.time() + 3000)

    def test_quota_disabled_and_turn(self):
        workers.next_task("pc", PROJECTS, ["claude"])
        a, _ = create_task("one")
        b, _ = create_task("two")
        workers.next_task("pc", PROJECTS, ["claude"])
        self.assertEqual(self.why(b), "turn")
        core.sql("UPDATE ais SET paused_until=? WHERE name='Claude'", time.time() + 900)
        self.assertEqual(self.why(b), "quota")
        team.enable_ai("Claude", False)
        self.assertEqual(self.why(b), "ai_off")
