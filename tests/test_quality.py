"""Checks before delivering, corrections, past history before asking the owner, and the cheap locator."""
from common import Base
import api
import core
import history
import mcp
import orchestrator
import projects
import quality
import spec
import team
import workers
from tasks import create_task

BLOCK = "<<<<<<< a.py\nx\n=======\ny\n>>>>>>>\n"
PC = [{"name": "site", "edit": True}, {"name": "shared", "edit": True, "share": True, "patch": True}]


class Quality(Base):
    def next(self, *vias):
        return workers.next_task("pc", PC, list(vias or ("claude",)))

    def step(self, a, text, *vias, **checks):
        t = self.next(*vias)
        self.assertEqual(t["id"], a)
        workers.report("pc", a, "done", text, 10, **checks)
        return t

    def outcome(self, a):
        t = self.task(a)
        return t["status"], t["verify"], t["result"]

    def test_simple_costs_nothing_extra(self):
        self.next()
        a, _ = create_task("x", level="simple")
        self.step(a, "answer")
        self.assertEqual(self.outcome(a), ("done", None, "answer"))
        self.assertEqual(self.task(a)["check_tokens"], 0)

    def test_wrong_work_goes_back_and_the_check_is_priced(self):
        self.next()
        a, _ = create_task("x")
        self.step(a, "bad")
        self.assertEqual(self.step(a, "FIX\n- the total is wrong")["model"], "haiku")
        t = self.step(a, "good")
        self.assertIn("the total is wrong", t["prompt"])
        self.assertIn("bad", t["prompt"])
        self.step(a, "**OK**")
        self.assertEqual(self.outcome(a), ("done", "fixed", "good"))
        t = self.task(a)
        self.assertEqual((t["tokens"], t["check_tokens"]), (40, 20))

    def test_never_loops_and_says_so(self):
        self.next()
        a, _ = create_task("x")
        for text in ("one", "FIX: bad", "two", "FIX: still bad"):
            self.step(a, text)
        self.assertEqual(self.outcome(a), ("done", "doubt", "two"))
        self.assertIn("still bad", mcp.use_tool("get_result", {"id": a}))

    def test_a_failed_correction_keeps_the_first_work(self):
        self.next()
        a, _ = create_task("x")
        self.step(a, "one")
        self.step(a, "FIX: bad")
        self.next()
        workers.report("pc", a, "failed", "crash")
        self.assertEqual(self.outcome(a), ("done", "doubt", "one"))

    def test_when_the_checker_fails_another_one_checks(self):
        both = ("claude", "codex")
        self.next(*both)
        a, _ = create_task("x")
        first = self.step(a, "work", *both)["via"]
        self.assertNotEqual(self.next(*both)["via"], first)
        workers.report("pc", a, "failed", "error: unexpected argument")
        self.assertEqual(self.next(*both)["via"], first)  # nobody else is left, so the author's AI, in a new conversation
        workers.report("pc", a, "done", "OK")
        self.assertEqual(self.outcome(a), ("done", "ok", "work"))

    def test_when_no_checker_works_it_says_so(self):
        both = ("claude", "codex")
        self.next(*both)
        a, _ = create_task("x")
        self.step(a, "work", *both)
        for _ in range(2):
            self.assertEqual(self.next(*both)["id"], a)
            workers.report("pc", a, "failed", "boom")
        self.assertIsNone(self.next(*both))
        self.assertEqual(self.outcome(a), ("done", None, "work"))
        self.assertEqual(self.task(a)["notes"], "boom")

    def test_a_review_asked_by_the_owner_goes_to_no_one_else(self):
        both = ("claude", "codex")
        self.next(*both)
        a, _ = create_task("x", review=True)
        self.step(a, "work", *both)
        self.next(*both)
        workers.report("pc", a, "failed", "boom")  # the author may not review itself
        self.assertIn("Review not available", self.outcome(a)[2])

    def test_project_tests(self):
        self.next()
        a, _ = create_task("x", project="site", edit=True)
        self.step(a, "did it", diff="d1", problems="The project's tests failed:\nboom")
        t = self.step(a, "fixed it", diff="d2", tested=True)
        self.assertIn("boom", t["prompt"])
        self.assertIn("already saved", t["prompt"])
        self.assertEqual(self.outcome(a), ("done", "auto", "fixed it"))  # passing tests spare the AI check

    def test_code_of_a_private_project_stays_with_claude(self):
        self.next("claude", "codex")
        a, _ = create_task("x", project="site", edit=True, review=True)
        self.step(a, "did it", "claude", "codex", diff="PRIVATE CODE")
        t = self.next("claude", "codex")
        self.assertEqual(t["via"], "codex")
        self.assertNotIn("PRIVATE CODE", t["prompt"])
        workers.report("pc", a, "done", "OK")
        b, _ = create_task("x", project="site", edit=True)
        self.step(b, "did it", "claude", "codex", diff="PRIVATE CODE")
        t = self.next("claude", "codex")
        self.assertEqual(t["via"], "claude")
        self.assertIn("PRIVATE CODE", t["prompt"])

    def api_ai(self, *answers):
        old, left, self.asked = api.ask_api, list(answers), []
        self.addCleanup(setattr, api, "ask_api", old)
        api.ask_api = workers.ask_api = lambda name, prompt, *_: (self.asked.append((name, prompt)), (left.pop(0), 0.5, 10, False))[1]
        self.addCleanup(setattr, workers, "ask_api", old)
        core.sql("INSERT INTO providers(name,url,key) VALUES('p','https://example.com/','k')")
        team.save_ai("Solo", "m", ["text"], "hard", 1, "p")

    def test_bad_edits_never_reach_the_files(self):
        self.api_ai(BLOCK, "FIX: breaks the login", BLOCK, "FIX: still does")
        self.next("none")
        a, _ = create_task("x", project="shared", edit=True)
        self.assertTrue(self.next("none")["gather"])
        workers.report("pc", a, "gathered", "FILES")
        for _ in range(4):
            self.assertTrue(api.work_api())
            self.assertIsNone(self.next("none"))
        status, verify, result = self.outcome(a)
        self.assertEqual((status, verify), ("failed", "doubt"))
        self.assertIn("No file was changed", result)
        self.assertEqual((self.task(a)["cost"], self.task(a)["check_cost"]), (2, 1))

    def test_rejected_edit_is_written_again(self):
        self.api_ai(BLOCK, BLOCK)
        self.next("none")
        a, _ = create_task("x", project="shared", edit=True, level="simple")
        self.next("none")
        workers.report("pc", a, "gathered", "FILES")
        api.work_api()
        self.assertEqual(self.next("none")["via"], "apply")
        workers.report("pc", a, "failed", "No file was changed: not found.", problems="not found in a.py")
        self.assertTrue(self.next("none")["gather"])  # the file may have changed meanwhile, so it is read again
        workers.report("pc", a, "gathered", "FILES")
        api.work_api()
        self.assertIn("not found in a.py", self.asked[1][1])
        self.assertEqual(self.next("none")["via"], "apply")
        workers.report("pc", a, "done", "Files changed: a.py", diff="d")
        self.assertEqual(self.outcome(a), ("done", None, "Files changed: a.py"))

    def test_history_before_the_owner(self):
        self.next()
        old, _ = create_task("Which currency do the invoices use?", project="site", level="simple")
        self.step(old, "The invoices always use Brazilian reais.")
        a, _ = create_task("Write the invoices page", project="site", level="simple")
        self.step(a, "NEED_ANSWER: which currency should the invoices use?")
        t = self.step(a, "NEED_ANSWER: which tax rate?")
        self.assertIn("Brazilian reais", t["prompt"])
        self.assertTrue(t["prompt"].endswith("Write the invoices page"))
        self.assertEqual(self.outcome(a), ("question", None, "which tax rate?"))
        b, _ = create_task("Something else", level="simple")  # no project: no history to look at
        self.step(b, "NEED_ANSWER: what?")
        self.assertEqual(self.outcome(b)[0], "question")

    def test_history_of_another_project_is_not_used(self):
        self.next()
        old, _ = create_task("currency invoices", project="shared", level="simple")
        self.step(old, "reais")
        self.assertEqual(history.recall("site", "currency invoices"), "")

    def test_criteria(self):
        self.next()
        a, _ = create_task("x", level="simple", criteria="Must rhyme")
        self.step(a, "roses")
        self.assertIn("Must rhyme", self.step(a, "OK")["prompt"])
        self.assertEqual(self.outcome(a), ("done", "ok", "roses"))

    def test_nobody_to_check_does_not_hold_the_work(self):
        self.next()
        a, _ = create_task("x")
        self.step(a, "work")
        core.sql("UPDATE computers SET beat=1")
        quality.release_stuck()
        self.assertEqual(self.outcome(a), ("done", None, "work"))

    def test_locator_is_cheaper_and_respects_sharing(self):
        self.api_ai("a.py: here")
        team.save_ai("Mini", "s", ["text"], "simple", 1, "p")
        self.next()
        a, _ = create_task("x", project="site")
        self.assertEqual(self.next()["locator"], {"via": "claude", "model": "haiku"})
        workers.report("pc", a, "done", "ok")
        core.sql("UPDATE tasks SET status='done'")
        self.next("none")
        b, _ = create_task("x", project="shared", ai="Solo")
        self.assertEqual(self.next("none")["locator"]["via"], "api")
        self.assertEqual(workers.locate("pc", b, "a.py: f"), "a.py: here")
        self.assertEqual(workers.locate("other", b, "a.py: f"), "")
        team.remove_ai("Mini")
        self.assertIsNone(orchestrator.locator(dict(self.task(b), ai="Solo")) if not core.sql("SELECT 1 FROM computers WHERE vias LIKE '%claude%'") else None)

    def test_spec_drafts_and_the_spec_as_a_rule(self):
        self.next()
        _, a, _ = spec.request("Add a cart", project="site", edit=True)
        self.step(a, "# Goal\nCart in reais")
        t = self.step(a, "OK")
        self.assertIn("Do not do the request itself", t["prompt"])  # a draft is judged as a draft
        spec.advance()
        self.assertEqual(projects.find("site")["spec"], "# Goal\nCart in reais")
        b = core.one("SELECT id FROM tasks WHERE purpose='build'")["id"]
        self.step(b, "built", diff="d")
        self.assertIn("Cart in reais", self.next()["prompt"])
        workers.report("pc", b, "done", "OK")
        self.assertEqual(self.outcome(b), ("done", "ok", "built"))

    def test_a_draft_that_asks_is_not_checked(self):
        self.next()
        for name, answer in (("site", "NEED_CONTEXT: Which currency?"), ("shared", "NEED_ANSWER: Which currency?")):
            _, a, _ = spec.request("Add a cart", project=name, edit=True)
            self.step(a, answer)
            self.assertEqual(self.outcome(a), ("done", None, "NEED_CONTEXT: Which currency?"))
            spec.advance()
            self.assertEqual(spec.pending(projects.find(name)["id"])["text"], "Which currency?")

    def test_notes_are_encrypted(self):
        self.next()
        a, _ = create_task("x", criteria="private rule")
        self.step(a, "one")
        self.step(a, "FIX: private problem")
        row = core.db.execute("SELECT notes, criteria FROM tasks WHERE id=?", (a,)).fetchone()
        self.assertEqual((type(row["notes"]), type(row["criteria"])), (bytes, bytes))
