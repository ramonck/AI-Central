"""Optimize first, then several AIs at once, always inside the spending cap."""
import json
import threading
import time

from common import Base
import api
import core
import costs
import optimize
import parallel
import projects
import tasks
import team
import waiting
import workers

SITE = [{"name": "site", "edit": True}, {"name": "notes", "edit": False}]
CAN = ["measure", "undo", "rules"]
GOOD = {"ready": True, "problems": [], "files": 9, "tokens": 9000, "typical": 900, "edit": True, "guide": "AGENTS.md", "covers": 100}
BAD = dict(GOOD, ready=False, problems=["guide", "big"], guide=None, covers=0, typical=9000, big=[["shop.py", 12000], ["huge.py", 90000]], big_count=2, tests="pass")
SPEC = """# Goal
A shop
PARTS:
1. Cart | files: cart.py | after: -
2. Payment | files: `pay.py`, web/pay/ | after: -
3. Page | files: web/ | after: 1

EVALS:
E1 [review] it sells"""


class Optimize(Base):
    def next(self, slots=3, pc="pc", can=CAN):
        return workers.next_task(pc, SITE, ["claude"], slots, can)

    def round(self):
        optimize.advance()
        parallel.advance()

    def measured(self, found):
        """The computer takes the chore and answers."""
        self.round()
        t = self.next()
        self.assertEqual((t["via"], t["what"]), ("chore", "measure"))
        optimize.received(t["id"], found)
        self.round()
        return t

    def site(self):
        return projects.find("site")

    def test_first_task_is_always_the_optimization(self):
        self.next()
        a, _ = tasks.create_task("Change the colour", "site", edit=True, level="simple")
        self.assertIsNone(self.next())  # not even before it is measured
        self.assertEqual(waiting.waiting(self.task(a))["code"], "tidy")
        self.assertTrue(self.measured(BAD)["tests"])
        split = self.next()
        self.assertIn("shop.py has about 12000 tokens", split["prompt"])
        self.assertEqual(split["rules"], {"move": True})
        self.assertIsNone(self.next())  # the index waits for the split, and the owner's task for both; huge.py is too big
        workers.report("pc", split["id"], "done", "moved", 500, tested=True, diff="d")
        self.assertEqual(self.task(split["id"])["status"], "done")  # the tests proved it: no AI is paid to check
        index = self.next()
        self.assertEqual(index["rules"], {"index": "AGENTS.md"})
        self.assertNotIn("Spec", index["prompt"])
        workers.report("pc", index["id"], "done", "written", 300, diff="d")
        self.round()
        chore = self.next()
        optimize.received(chore["id"], GOOD)
        self.assertEqual(self.next()["id"], a)
        ready = json.loads(self.site()["ready"])
        self.assertEqual((ready["first"]["typical"], ready["now"]["typical"], ready["cost"], ready["done"]), (9000, 900, [800, 0], 2))
        self.assertEqual([h["text"] for h in core.sql("SELECT * FROM history WHERE kind='request'")], ["Change the colour"])

    def test_ready_or_not_changeable_goes_straight_to_work(self):
        self.next()
        a, _ = tasks.create_task("x", "site", level="simple")
        b, _ = tasks.create_task("y", "notes", level="simple")
        self.round()
        optimize.received(self.next()["id"], GOOD)
        optimize.received(self.next()["id"], dict(BAD, edit=False))
        self.round()
        self.assertEqual({self.next()["id"], self.next()["id"]}, {a, b})
        self.assertEqual(json.loads(projects.find("notes")["ready"])["why"], "read_only")

    def test_code_only_moves_with_passing_tests(self):
        for tests, why in ((None, "no_tests"), ("fail", "tests_fail")):
            self.setUp()
            self.next()
            tasks.create_task("x", "site", edit=True)
            self.measured(dict(BAD, tests=tests))
            self.assertEqual(self.next()["rules"], {"index": "AGENTS.md"})
            self.assertEqual(json.loads(self.site()["ready"])["why"], why)

    def test_never_blocks_for_good(self):
        self.next(can=[])  # an older worker cannot measure
        a, _ = tasks.create_task("x", "site", level="simple")
        self.round()
        self.assertEqual(self.next(can=[])["id"], a)
        b, _ = tasks.create_task("y", "site", level="simple")
        self.assertIsNone(self.next())
        self.measured({"error": "boom"})
        self.assertEqual(self.next()["id"], b)
        optimize.act("again", self.site()["id"])
        c, _ = tasks.create_task("z", "site", level="simple")
        self.measured(BAD)
        optimize.act("skip", self.site()["id"])
        self.assertEqual(self.next()["id"], c)
        self.assertEqual({t["status"] for t in core.sql("SELECT status FROM tasks WHERE purpose='tidy'")}, {"cancelled"})

    def test_existing_projects_wait_for_the_first_request(self):
        self.next()
        projects.ensure("site")
        core.sql("UPDATE projects SET created=1")
        self.measured(BAD)
        self.assertEqual((self.site()["prep"], self.next()), ("due", None))  # measuring is free, optimizing is not
        tasks.create_task("x", "site")
        self.round()
        self.assertEqual(self.site()["prep"], "tidy")

    def test_undo(self):
        self.next()
        projects.ensure("site")
        self.measured(dict(BAD, problems=["guide"]))
        t = self.next()
        workers.report("pc", t["id"], "done", "written", diff="d")
        self.round()
        optimize.received(self.next()["id"], GOOD)
        optimize.act("undo", self.site()["id"])
        u = self.next()
        self.assertEqual((u["what"], u["tasks"]), ("undo", [t["id"]]))
        optimize.received(u["id"], {"undone": True})
        ready = json.loads(self.site()["ready"])
        self.assertEqual((ready["undone"], ready["now"]["ready"], self.site()["prep"]), (True, False, "ok"))

    def test_numbers_from_a_computer_are_cleaned(self):
        r = optimize.clean({"problems": ["guide", "<b>"], "big": [["a", 5], "x", [1, 2, 3]], "typical": "1", "covers": -5, "tests": "yes", "extra": 1})
        self.assertEqual((r["problems"], r["big"], r["typical"], r["covers"], r["tests"], "extra" in r), (["guide"], [["a", 5]], 0, 0, None, False))


class Parallel(Base):
    def setUp(self):
        super().setUp()
        self.next()
        projects.ensure("site")
        core.sql("UPDATE projects SET prep='ok'")

    next = Optimize.next

    def test_reads_the_parts(self):
        rest, parts = parallel.cut_parts(SPEC)
        self.assertEqual(rest, "# Goal\nA shop\n\nEVALS:\nE1 [review] it sells")
        self.assertEqual([(p["title"], p["files"], p["needs"]) for p in parts],
                         [("Cart", ["cart.py"], []), ("Payment", ["pay.py", "web/pay/"], []), ("Page", ["web/"], [0, 1])])  # web/ holds web/pay/
        for text in ("no parts", "x\nPARTS\n1. a | files: a.py\n", "x\nPARTS\n1. a | files: a.py\n2. b | files: ./a.py\n", "x\nPARTS\n1. a | files: a\n2. b | files: b | after: 1\n"):
            self.assertEqual(parallel.cut_parts(text)[1], [], text)

    def test_parts_run_together_in_order(self):
        group = parallel.build("Make a shop", "site", parallel.cut_parts(SPEC)[1], level="simple") - 3
        a, b = self.next(), self.next()
        self.assertEqual((a["id"], b["id"]), (group, group + 1))
        self.assertIn("Do only this part: Cart", a["prompt"])
        self.assertIn("- Payment: pay.py, web/pay/", a["prompt"])
        self.assertIsNone(self.next())
        self.assertEqual(waiting.waiting(self.task(group + 2))["code"], "parts")
        workers.report("pc", a["id"], "done", "ok")
        self.assertIsNone(self.next())
        workers.report("pc", b["id"], "done", "ok")
        self.assertEqual(self.next()["id"], group + 2)
        self.assertEqual(parallel.state(group)[0], "running")
        workers.report("pc", group + 2, "done", "ok")
        self.assertIn("Several AIs have just done", self.next()["prompt"])
        workers.report("pc", group + 3, "done", "ok")
        self.assertEqual(parallel.state(group)[0], "done")

    def test_a_failed_part_stops_only_what_needs_it(self):
        group = parallel.build("Make a shop", "site", [dict(p, needs=[0] if i == 2 else []) for i, p in enumerate(parallel.cut_parts(SPEC)[1])], level="simple") - 3
        self.next(), self.next()
        workers.report("pc", group, "failed", "no")
        parallel.advance()
        self.assertEqual([t["status"] for t in parallel.state(group)[1]], ["failed", "running", "failed", "failed"])
        limit, tasks.MAX_QUEUE = tasks.MAX_QUEUE, 2
        before = core.one("SELECT COUNT(*) n FROM tasks")["n"]
        self.refused("queue_full", parallel.build, "x", "site", parallel.cut_parts(SPEC)[1])
        tasks.MAX_QUEUE = limit
        self.refused("ai_disabled", parallel.build, "x", "site", parallel.cut_parts(SPEC)[1], ai=core.sql("UPDATE ais SET enabled=0 WHERE name='ChatGPT'") or "ChatGPT")
        self.assertEqual(core.one("SELECT COUNT(*) n FROM tasks")["n"], before)  # all parts or none

    def test_waiting_counts_places(self):
        last = [tasks.create_task("x", level="simple")[0] for _ in range(3)][-1]
        self.next(2), self.next(2)
        self.assertEqual(waiting.waiting(self.task(last))["code"], "turn")
        core.sql("UPDATE computers SET slots=3")
        self.assertIsNone(waiting.waiting(self.task(last)))


class Cap(Base):
    def ais(self, price=None):
        core.sql("INSERT INTO providers(name,url,key) VALUES('p','http://127.0.0.1:1/','key')")
        team.save_ai("Paid", "x/y", ["text"], "simple", 1, "p", True, None, price, price)

    def test_calls_at_the_same_time_cannot_pass_the_cap(self):
        self.ais(100)  # each answer may cost 0.80
        core.sql("INSERT INTO settings VALUES('cap','2')")
        for _ in range(5):
            tasks.create_task("x", level="simple", ai="Paid")
        self.assertEqual([bool(api.claim()[0]) for _ in range(5)], [True, True, False, False, False])
        core.sql("DELETE FROM holds")
        core.sql("UPDATE tasks SET status='queued'")
        core.sql("UPDATE ais SET price_in=NULL, price_out=NULL")  # unknown price: one at a time
        self.assertEqual([bool(api.claim()[0]) for _ in range(3)], [True, False, False])

    def test_threads(self):
        self.ais(1)
        for _ in range(4):
            tasks.create_task("x", level="simple", ai="Paid")
        real, now, most = api.ask_api, [], []

        def slow(*_):
            now.append(1)
            most.append(len(now))
            time.sleep(0.2)
            now.pop()
            return "ok", 0.01, 5, False
        api.ask_api = slow
        self.addCleanup(setattr, api, "ask_api", real)
        end = time.time() + 20
        while core.one("SELECT 1 FROM tasks WHERE finished IS NULL") and time.time() < end:
            api.start_api()
            time.sleep(0.05)
        self.assertEqual({t["status"] for t in core.sql("SELECT status FROM tasks")}, {"done"})
        self.assertEqual(max(most), api.AT_ONCE)
        while threading.active_count() > 1 and time.time() < end:
            time.sleep(0.01)
        self.assertEqual((core.sql("SELECT * FROM holds"), costs.spent()), ([], 0))
