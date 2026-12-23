"""Plans are used evenly, and an AI that fails, stops or hits its limit never leaves a task lost, repeated or stuck."""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from common import Base
import api
import balance
import core
import costs
import orchestrator
import quota
import tasks
import team
import workers
from waiting import waiting

DAY = 86400


class Balance(Base):
    def setUp(self):
        super().setUp()
        self.connect()

    def used(self, via, week, passed=0.5, short=0):
        """`week`: share of the weekly limit used, after `passed` of the week."""
        now = time.time()
        costs.record_quota(via, {"seven_day": [week, now + 7 * DAY * (1 - passed)], "five_hour": [short, now + 9000]})

    def who(self, *a, **k):
        return orchestrator.plan(*(a or (None, "text", "x")), **k)["ai"]

    def test_the_most_used_plan_is_spared(self):
        self.assertEqual(self.who(), "Claude")
        self.used("claude", 0.9)
        self.used("codex", 0.3)
        self.assertEqual(self.who(), "ChatGPT")
        self.used("codex", 0.95)
        self.assertEqual(self.who(), "Claude")

    def test_what_is_left_at_the_end_of_the_week_is_used(self):
        self.used("claude", 0.6, passed=0.95)  # most used, but about to reset
        self.used("codex", 0.5, passed=0.3)
        self.assertEqual(self.who(), "Claude")

    def test_a_short_limit_counts_only_when_it_is_near(self):
        self.used("claude", 0.5, short=0.7)
        self.used("codex", 0.5)
        self.assertEqual(self.who(), "Claude")
        self.used("claude", 0.5, short=0.95)
        self.assertEqual(self.who(), "ChatGPT")

    def test_switched_off(self):
        self.used("claude", 0.9)
        self.used("codex", 0.1)
        balance.switch(False)
        self.assertEqual(self.who(), "Claude")
        self.assertFalse(balance.view()["on"])
        self.refused("bad_request", balance.switch, "yes")

    def test_the_right_ai_still_comes_first(self):
        core.sql("UPDATE ais SET kinds='code' WHERE name='ChatGPT'")
        self.used("claude", 0.9)
        self.assertEqual(self.who(), "Claude")
        core.sql("UPDATE ais SET kinds='text,code' WHERE name='ChatGPT'")
        self.used("claude", 0.6)  # Claude opens the files of a project; the others see excerpts
        self.used("codex", 0.45)
        self.assertEqual(self.who("shared", "code", "x", level="hard"), "Claude")
        self.assertEqual(self.who("site", "code", "x"), "Claude")  # not shared, whatever was used
        self.used("claude", 0.95)
        self.assertEqual(self.who("shared", "code", "x", level="medium"), "ChatGPT")

    def test_a_plan_that_says_nothing_is_only_an_estimate(self):
        costs.record_usage("Claude", 900_000, 0)
        costs.record_usage("ChatGPT", 100_000, 0)
        self.assertEqual(self.who(), "ChatGPT")
        self.assertEqual([p["reported"] for p in balance.view()["plans"]], [False, False])

    def test_little_use_says_nothing(self):
        costs.record_usage("Claude", 900, 0)
        self.assertEqual(self.who(), "Claude")

    def test_a_queued_task_does_not_jump_around(self):
        self.used("claude", 0.5)
        self.used("codex", 0.5)
        a, _ = tasks.create_task("x")
        self.used("claude", 0.56)
        orchestrator.reassess()
        self.assertEqual(self.task(a)["ai"], "Claude")
        self.used("claude", 0.8)
        orchestrator.reassess()
        self.assertEqual(self.task(a)["ai"], "ChatGPT")

    def test_all_plans_used_up_goes_to_pay_per_use_within_the_cap(self):
        self.openrouter()
        self.used("claude", 1)
        self.used("codex", 1)
        a, p = tasks.create_task("Summarize this")
        self.assertEqual(p["ai"], "Cheap")
        core.sql("INSERT INTO spending VALUES(?,5)", costs.month())
        orchestrator.reassess()
        self.assertIn(self.task(a)["ai"], ("Claude", "ChatGPT"))
        self.assertEqual(waiting(self.task(a))["code"], "quota")
        self.assertIsNone(self.connect())  # and it waits, instead of failing or paying
        core.sql("UPDATE quotas SET resets=1")
        self.assertEqual(self.connect()["id"], a)

    def test_the_checker_is_spared_too(self):
        self.used("claude", 0.9)
        self.used("codex", 0.1)
        a, _ = tasks.create_task("x", ai="Claude")
        self.connect()
        workers.report("pc", a, "done", "work")
        self.assertEqual(self.task(a)["reviewer"], "ChatGPT")

    def test_limit_of_one_model(self):
        a, _ = tasks.create_task("x", level="hard")
        self.assertEqual(self.connect()["model"], "opus")
        workers.report("pc", a, "no_quota", resets=time.time() + DAY, limit="seven_day_opus")
        self.assertEqual(self.task(a)["ai"], "ChatGPT")
        self.assertEqual(self.who(None, "text", "x", level="medium"), "Claude")
        self.assertEqual(self.who(None, "text", "x", level="hard"), "ChatGPT")

    def test_limit_of_one_model_does_not_run_in_circles(self):
        a, _ = tasks.create_task("x", level="medium", ai="Claude")
        self.connect()
        workers.report("pc", a, "no_quota", resets=time.time() + DAY, limit="seven_day_opus")
        self.assertIsNone(self.connect())
        self.assertEqual(waiting(self.task(a))["code"], "quota")

    def test_enabling_again_forgets_a_used_up_limit(self):
        self.used("claude", 1)
        self.assertEqual(self.who(), "ChatGPT")
        team.enable_ai("Claude", True)
        self.assertEqual(self.who(), "Claude")

    def test_nonsense_from_a_computer(self):
        for bad in (None, 3, [], {"claude": 5}, {"codex": {"seven_day": ["x", None]}}, {"other": {"seven_day": [1, 2]}}):
            costs.record_quotas(bad)
        self.assertEqual(core.sql("SELECT * FROM quotas"), [])

    def test_view(self):
        self.used("claude", 0.9)
        self.used("codex", 1)
        claude, chatgpt = balance.view()["plans"]
        self.assertEqual((claude["state"], chatgpt["state"]), ("ahead", "full"))
        self.assertAlmostEqual(claude["limits"][1]["even"], 0.5, 1)


class Failures(Base):
    def start(self, **k):
        self.connect()
        a, _ = tasks.create_task("x", **k)
        return a, self.connect()

    def test_another_ai_takes_over_once_each(self):
        a, t = self.start()
        self.assertEqual(t["via"], "claude")
        workers.report("pc", a, "failed", "The AI ended without an answer.")
        t = self.connect()
        self.assertEqual((t["id"], t["via"]), (a, "codex"))
        workers.report("pc", a, "failed", "broken")
        self.assertEqual((self.task(a)["status"], self.task(a)["result"]), ("failed", "broken"))
        self.assertIsNone(self.connect())

    def test_never_more_than_three_ais(self):
        self.openrouter()
        a, _ = self.start()
        workers.report("pc", a, "failed", "1")
        self.connect()
        workers.report("pc", a, "failed", "2")
        self.assertIn(self.task(a)["ai"], ("Cheap", "Strong"))
        with mock.patch.object(api, "ask_api", side_effect=api.Refused("x", "3")) as asked:
            while api.work_api():
                pass
        self.assertEqual((self.task(a)["status"], asked.call_count), ("failed", 1))

    def test_edits_start_again_only_when_nothing_was_changed(self):
        self.connect()
        a, t = self.start(project="shared", edit=True)
        workers.report("pc", a, "failed", "Took too long.")
        self.assertEqual(self.task(a)["status"], "failed")
        core.sql("UPDATE computers SET projects=?", json.dumps([{"name": "shared", "edit": True, "share": True, "patch": True}]))
        a, _ = tasks.create_task("x", project="shared", edit=True)
        core.sql("UPDATE tasks SET status='running', executor='pc' WHERE id=?", a)
        workers.report("pc", a, "failed", "Took too long.", untouched=True)
        self.assertEqual((self.task(a)["status"], self.task(a)["ai"]), ("queued", "ChatGPT"))

    def test_the_owners_choice_is_respected(self):
        a, _ = self.start(ai="Claude")
        workers.report("pc", a, "failed", "no")
        self.assertEqual(self.task(a)["status"], "failed")

    def test_computer_that_went_away(self):
        self.openrouter()
        a, _ = self.start()
        core.sql("UPDATE tasks SET beat=1")
        core.sql("UPDATE computers SET beat=1")
        tasks.housekeeping()
        t = self.task(a)
        self.assertEqual((t["status"], t["ai"]), ("queued", "Claude"))  # waits for it, then pays (orchestrator.WAIT)
        self.assertTrue(workers.heartbeat("pc", a, "x"))  # the old attempt is told to stop
        workers.report("pc", a, "done", "late")  # and cannot answer twice
        self.assertEqual(self.task(a)["status"], "queued")
        self.assertEqual(self.connect()["id"], a)
        for _ in range(2):
            core.sql("UPDATE tasks SET beat=1")
            tasks.housekeeping()
            self.connect()
        self.assertEqual(self.task(a)["status"], "failed")  # not forever

    def test_computer_that_went_away_while_editing(self):
        a, _ = self.start(project="site", edit=True)
        core.sql("UPDATE tasks SET beat=1")
        tasks.housekeeping()
        self.assertEqual(self.task(a)["status"], "failed")

    def test_cancelled_stays_cancelled(self):
        a, _ = self.start()
        tasks.cancel_task(a)
        workers.report("pc", a, "failed", "no")
        self.assertEqual(self.task(a)["status"], "cancelled")


PROGRAM = """import sys, json
if %r == "slow":
    import time; time.sleep(60)
for line in sys.stdin:
    m = json.loads(line)
    if m.get("method") == "account/rateLimits/read" or m.get("type") == "control_request":
        print("noise"); print(json.dumps(%r), flush=True)
"""


class Reading(unittest.TestCase):
    """What the programs answer, in the format of Codex 0.180 and Claude Code 2.1.357."""

    def program(self, answer, slow=""):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        file = Path(folder.name, "program.py")
        file.write_text(PROGRAM % (slow, answer), "utf-8")
        real = quota.subprocess  # only this file sees the stand-in: on Windows, ending a program needs the real one
        fake = SimpleNamespace(Popen=lambda cmd, **k: real.Popen([sys.executable, str(file)], **k), PIPE=real.PIPE, DEVNULL=real.DEVNULL)
        patch = mock.patch.object(quota, "subprocess", fake)
        patch.start()
        self.addCleanup(patch.stop)

    def test_chatgpt(self):
        window = lambda used, minutes, at: {"usedPercent": used, "windowDurationMins": minutes, "resetsAt": at}
        self.program({"id": 1, "result": {"rateLimits": {"primary": window(25, 300, 1000), "secondary": window(60, 10080, 2000)}}})
        self.assertEqual(quota.chatgpt("codex", ["shell_tool"]), {"five_hour": [0.25, 1000], "seven_day": [0.6, 2000]})

    def test_chatgpt_without_login(self):
        self.program({"id": 1, "error": {"code": -32600, "message": "codex account authentication required to read rate limits"}})
        self.assertEqual(quota.chatgpt("codex", []), {})

    def test_claude(self):
        limits = {"five_hour": {"utilization": 40, "resets_at": "2026-12-23T12:00:00Z"}, "seven_day_opus": None, "model_scoped": [], "extra_usage": {"utilization": 90}}
        self.program({"type": "control_response", "response": {"response": {"rate_limits": limits}}})
        self.assertEqual(quota.claude("claude"), {"five_hour": [0.4, 1798027200.0]})

    def test_surprises_never_stop_the_worker(self):
        self.program({"type": "control_response", "response": {"response": {"rate_limits": {"five_hour": 7}}}})
        r = quota.Reader({"claude": "claude"}, None)
        self.assertEqual(r.take(), {})
        r.thread.join(20)
        self.assertEqual(r.take(), {})
        self.assertEqual(quota.Reader({}, None).take(), {})

    def test_a_program_that_does_not_answer(self):
        self.program({}, "slow")
        with mock.patch.object(quota, "MAX_WAIT", 1):
            began = time.time()
            self.assertIsNone(quota.talk(["x"], [{}], lambda e: True))
        self.assertLess(time.time() - began, 15)

    def test_fresh_numbers_are_sent_once(self):
        r = quota.Reader({"claude": "x"}, None)
        r.ways["claude"] = lambda: {"five_hour": [0.1, 5]}
        r.take()
        r.thread.join(5)
        self.assertEqual((r.take(), r.take()), ({"claude": {"five_hour": [0.1, 5]}}, {}))


if __name__ == "__main__":
    unittest.main()
