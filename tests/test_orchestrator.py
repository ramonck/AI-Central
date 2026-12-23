import time

from common import Base
import api
import core
import costs
import orchestrator
import tasks
import team
import workers


class Orchestrator(Base):
    def test_level_and_model(self):
        self.connect()
        self.assertEqual(orchestrator.explain(orchestrator.plan(None, "text", "Resuma este texto"))["ai"]["model"], "haiku")
        self.assertEqual(orchestrator.explain(orchestrator.plan(None, "text", "Design the architecture"))["ai"]["model"], "opus")
        self.assertEqual(orchestrator.plan(None, "text", "Design the architecture", level="simple")["level"], "simple")

    def test_subscription_comes_first(self):
        self.connect()
        self.openrouter()
        self.assertEqual(orchestrator.plan(None, "text", "x")["ai"], "Claude")
        self.assertEqual(orchestrator.plan(None, "text", "x", review=True)["reviewer"], "ChatGPT")

    def test_openrouter_picks_cheapest_that_is_enough(self):
        self.openrouter()
        self.assertEqual(orchestrator.plan(None, "text", "x", level="simple")["ai"], "Cheap")
        self.assertEqual(orchestrator.plan(None, "text", "x", level="medium")["ai"], "Strong")

    def test_quota_falls_back_and_project_waits(self):
        self.connect()
        self.openrouter()
        a, _ = tasks.create_task("Summarize this")
        self.assertEqual(self.connect()["id"], a)
        workers.report("pc", a, "no_quota", resets=time.time() + 900)
        self.assertEqual(self.task(a)["ai"], "ChatGPT")
        self.connect()
        workers.report("pc", a, "no_quota")
        self.assertEqual(self.task(a)["ai"], "Cheap")
        b, p = tasks.create_task("look", project="site")
        self.assertEqual(p["ai"], "Claude")
        self.assertIsNone(self.connect())

    def test_offline_waits_before_paying(self):
        self.connect()
        self.openrouter()
        core.sql("UPDATE computers SET beat=1")
        a, p = tasks.create_task("Summarize this")
        self.assertEqual(p["ai"], "Claude")
        self.assertEqual(orchestrator.plan(None, "text", "Summarize", urgent=True)["ai"], "Cheap")
        core.sql("UPDATE tasks SET created=created-?", orchestrator.WAIT + 1)
        orchestrator.reassess()
        self.assertEqual(self.task(a)["ai"], "Cheap")

    def test_cap_blocks_paid(self):
        self.openrouter()
        core.sql("INSERT INTO spending VALUES(?,5)", costs.month())
        self.refused("no_ai_ready", orchestrator.plan, None, "text", "x")

    def test_escalation_and_review(self):
        self.connect()
        a, _ = tasks.create_task("do", level="simple", review=True)
        self.assertEqual(self.connect()["model"], "haiku")
        workers.report("pc", a, "escalate")
        self.assertEqual(self.connect()["model"], "sonnet")
        workers.report("pc", a, "done", "work", 10)
        t = self.connect()
        self.assertEqual(t["via"], "codex")
        self.assertIn("work", t["prompt"])
        workers.report("pc", a, "failed", "oops", 5)
        t = self.task(a)
        self.assertEqual((t["status"], t["tokens"]), ("done", 15))
        self.assertIn("work", t["result"])

    def test_disabled_ai(self):
        self.connect()
        team.enable_ai("Claude", False)
        self.assertEqual(orchestrator.plan(None, "text", "x")["ai"], "ChatGPT")
        self.refused("ai_disabled", orchestrator.plan, None, "text", "x", "Claude")
        self.refused("no_project_ai", orchestrator.plan, "site", "text", "x")


class AnySingleAi(Base):
    """No AI is mandatory: each one alone must be enough."""

    def only(self, via):
        self.connect((via,))
        for project in (None, "shared"):
            a, p = tasks.create_task("look at the code", project=project)
            self.assertIsNone(p["reviewer"])
            t = self.connect((via,))
            self.assertEqual((t["id"], t["via"], t["project"]), (a, via, project))
            workers.report("pc", a, "done", "the work")
            t = self.connect((via,))  # alone, it checks its own work in a new conversation
            self.assertEqual((t["id"], t["via"], t["edit"]), (a, via, False))
            workers.report("pc", a, "done", "OK")
            t = self.task(a)
            self.assertEqual((t["status"], t["result"], t["verify"]), ("done", "the work", "ok"))
        self.refused("no_reviewer", orchestrator.plan, None, "text", "x", review=True)

    def test_only_claude(self):
        self.only("claude")

    def test_only_chatgpt(self):
        self.only("codex")
        self.refused("no_project_ai", tasks.create_task, "x", project="site")
        self.refused("no_project_ai", tasks.create_task, "x", project="shared", edit=True)

    def with_api(self, answer):
        old = api.ask_api
        self.addCleanup(setattr, api, "ask_api", old)
        api.ask_api = answer
        core.sql("INSERT INTO providers VALUES('gemini','https://example.com/','k')")

    def test_only_api_without_any_computer(self):
        self.with_api(lambda name, *_: ("answer by " + name, 0.01, 9, False))
        team.save_ai("Gemini", "flash", ["text"], "simple", 1, "gemini")
        a, p = tasks.create_task("hard thing", level="hard")
        self.assertTrue(api.work_api())
        self.assertEqual(self.task(a)["result"], "answer by Gemini")

    def test_api_reads_shared_project(self):
        seen = []
        self.with_api(lambda name, prompt, *_: (seen.append(prompt) or "ok", 0, 1, False))
        team.save_ai("Gemini", "flash", ["text"], "simple", 1, "gemini")
        self.connect(())
        a, _ = tasks.create_task("look", project="shared")
        self.assertFalse(api.work_api())
        self.assertTrue(self.connect(())["gather"])
        workers.report("pc", a, "gathered", "FILES")
        self.assertTrue(api.work_api())
        self.assertIn("FILES", seen[0])
        self.assertTrue(api.work_api())
        self.assertNotIn("FILES", seen[1])  # the check stays small
        self.assertEqual(self.task(a)["status"], "done")

    def test_next_ai_takes_over(self):
        def answer(name, *_):
            if name == "A":
                raise api.Unavailable("api", "A: limit reached.")
            return "by " + name, 0, 1, False
        self.with_api(answer)
        team.save_ai("A", "a", ["text"], "simple", 1, "gemini")
        a, _ = tasks.create_task("x")
        api.work_api()
        self.assertEqual(self.task(a)["status"], "failed")  # alone: says why
        team.enable_ai("A", True)
        team.save_ai("B", "b", ["text"], "hard", 9, "gemini")
        a, p = tasks.create_task("x", level="simple")
        self.assertEqual(p["ai"], "A")
        api.work_api()
        api.work_api()
        self.assertEqual(self.task(a)["result"], "by B")

    def test_free_api_beats_paid(self):
        self.openrouter()
        team.save_ai("Local", "llama", ["text"], "simple", 9, "openrouter", paid=False)
        self.assertEqual(orchestrator.plan(None, "text", "x", level="hard")["ai"], "Local")
