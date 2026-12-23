"""What the AIs say to each other, what they cost and why a task waits."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from common import Base, PROJECTS
import api
import core
import costs
import rates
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
        used = {r["ai"]: r["tokens"] for r in costs.costs()["included"]}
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
        self.assertEqual(tuple(costs.costs()["paid"][0][k] for k in ("cost", "unpriced")), (2.25, 1))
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


class Plans(Base):
    def test_money_only_for_pay_per_use(self):
        self.connect()
        self.openrouter()
        costs.record_usage("Claude", 900, 0)
        costs.record_usage("Cheap", 50, 0.2)
        costs.record_usage("Strong", 70, None)
        costs.record_usage("Pictures", 0, 0.1)  # a studio service is not in the team
        c = costs.costs()
        self.assertEqual([r["ai"] for r in c["paid"]], ["Cheap", "Pictures", "Strong"])
        self.assertEqual([(r["ai"], r["cost"], r["tokens"]) for r in c["included"]], [("Claude", 0, 900)])

    def test_quota(self):
        costs.record_usage("Claude", 900, 0)
        costs.record_quota("claude", {"five_hour": [0.42, time.time() + 900], "seven_day": [0.9, time.time() - 1], "bad": ["x", 1]})
        self.assertEqual([(q["span"], q["used"]) for q in costs.costs()["included"][0]["quota"]], [("five_hour", 0.42)])
        costs.record_quota("claude", None)  # an older worker

    def test_rate(self):
        old, before = rates.fetch, rates.latest
        self.addCleanup(setattr, rates, "fetch", old)
        self.addCleanup(setattr, rates, "latest", before)
        rates.fetch = lambda *a, **k: (None, b'[{"data":"22/12/2026","valor":"5.6635"}]')
        rates.update()
        self.assertEqual(rates.rate(), {"brl": 5.6635, "date": "22/12/2026"})
        rates.fetch = lambda *a, **k: (None, b'[{"data":"23/12/2026","valor":"0"}]')
        self.assertRaises(ValueError, rates.update)
        self.assertEqual(rates.rate()["brl"], 5.6635)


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
