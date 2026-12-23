import time

from common import Base
import core
import history
import projects
import schedules
import spec
import tasks
import workers

REPO = "https://github.com/someone/shop"


class Projects(Base):
    def do(self, answer, status="done"):
        """The computer takes the next task and answers. Returns what the AI received."""
        t = self.connect()
        workers.report("pc", t["id"], status, answer)
        return t

    def test_create_and_limits(self):
        self.connect()
        a = projects.create("Loja de açaí", "site", "Sell more.")
        self.refused("name_taken", projects.create, "Loja de açaí", "site")
        self.refused("no_name", projects.create, " ", "site")
        self.refused("needs_repo", projects.create, "x", "")
        self.refused("needs_repo", projects.create, "x", "https://user:pass@example.com/x")
        self.refused("too_long", projects.create, "x", "site", "x" * 5000)
        tasks.create_task("Look at it", "Loja de açaí")
        t = self.do("ok")
        self.assertEqual(t["project"], "site")
        self.assertIn("Sell more.", t["prompt"])
        self.assertTrue(t["prompt"].endswith("Look at it"))
        self.assertEqual(t["words"], "Look at it")
        self.assertEqual([p["entries"] for p in projects.overview()], [2])
        projects.save(a, "site", "Other")
        self.assertEqual(projects.by_id(a)["context"], "Other")

    def test_only_an_address(self):
        self.connect()
        projects.create("Shop", REPO)
        self.refused("needs_folder", spec.request, "x", project="Shop", edit=True)
        spec.request("Ideas?", project="Shop")
        self.assertIsNone(self.do("ok")["project"])

    def test_spec_before_changes(self):
        self.connect()
        made, a, _ = spec.request("Add a cart", project="site", edit=True, review=True)
        self.assertEqual(made, "spec")
        t = self.do("# Goal\nA cart")
        self.assertFalse(t["edit"])
        self.assertIn("Do not do the request yet", t["prompt"])
        self.refused("needs_spec", spec.request, "x", project="site", edit=True, frequency="daily", hour="08:00")
        site = projects.find("site")["id"]
        draft = spec.pending(site)
        self.assertEqual((draft["task"], draft["prompt"], draft["text"]), (a, "Add a cart", "# Goal\nA cart"))
        self.refused("no_spec", spec.approve, site, " ", a)
        spec.approve(site, "# Goal\nA small cart", a)
        self.refused("no_task", spec.approve, site, "again", a)
        self.assertIsNone(spec.pending(site))
        t = self.connect()
        self.assertTrue(t["edit"])
        self.assertIn("A small cart", t["prompt"])
        self.assertTrue(t["prompt"].endswith("Add a cart"))
        self.assertEqual(self.task(t["id"])["review"], 1)
        self.assertEqual([h["kind"] for h in history.timeline(site)], ["spec", "draft", "request"])  # the request is there once
        self.assertEqual(spec.request("More", project="site", edit=True)[0], "task")
        self.assertEqual(spec.request("Change the goal", project="site", spec=True)[0], "spec")

    def test_failed_approval_keeps_the_draft(self):
        self.connect()
        _, a, _ = spec.request("Add a cart", project="site", edit=True)
        self.do("draft")
        site = projects.find("site")["id"]
        limit, tasks.MAX_QUEUE = tasks.MAX_QUEUE, 0
        try:
            self.refused("queue_full", spec.approve, site, "text", a)
        finally:
            tasks.MAX_QUEUE = limit
        self.assertEqual(projects.by_id(site)["version"], 0)
        self.assertEqual(spec.pending(site)["task"], a)
        spec.discard(site)
        self.assertIsNone(spec.pending(site))

    def test_recall(self):
        self.connect()
        for ask, answer in (("Qual cor usamos no botão de comprar?", "Verde escuro, número 0a5."), ("Resuma as vendas", "Subiram 5%."),
                            ("Envie o boletim", "Enviado na segunda.")):
            tasks.create_task(ask, "site")
            self.do(answer)
        site = projects.find("site")["id"]
        self.assertIn("Verde escuro", history.recall(site, "Mudar a cor dos botões"))
        self.assertNotIn("Subiram", history.recall("site", "Mudar a cor dos botões"))
        self.assertEqual(history.recall(site, "Kubernetes"), "")
        self.assertEqual(history.recall("nothing", "cor"), "")
        history.remember(site, "question", "Claude", "Qual moeda?", 99)
        history.remember(site, "decision", "", "Sempre em reais", 99)
        self.assertIn("reais", history.recall(site, "moeda do preço"))
        tasks.create_task("Resuma as vendas " + "muito " * 3000, "site")
        self.do("Vendas. " * 5000)
        self.assertLessEqual(len(history.recall(site, "vendas", 900)), 900)
        tasks.create_task("Kubernetes", "site")
        self.assertIn("Vendas", self.connect()["prompt"])  # the last exchange always goes along

    def test_history_outlives_tasks(self):
        self.connect()
        a, _ = tasks.create_task("x", "site")
        self.do("kept")
        core.sql("UPDATE tasks SET finished=1")
        tasks.housekeeping()
        self.assertEqual(core.sql("SELECT * FROM tasks"), [])
        self.assertEqual([h["text"] for h in history.timeline(projects.find("site")["id"])], ["kept", "x"])

    def test_chat_keeps_nothing(self):
        self.connect()
        a, _ = tasks.create_task("My name is Ana", chat=True)
        self.do("Hi Ana")
        b, _ = tasks.create_task("What is my name?", chat=True)
        self.assertIn("Hi Ana", self.connect()["prompt"])
        self.assertEqual(core.sql("SELECT * FROM history"), [])
        tasks.new_chat()
        self.refused("no_task", tasks.find_task, a)
        workers.report("pc", b, "done", "Ana")  # finished while the owner was erasing
        tasks.housekeeping()
        for row in core.sql("SELECT * FROM tasks"):
            self.assertEqual((row["prompt"], row["context"], row["result"]), ("", None, None))
        self.assertEqual(core.sql("SELECT * FROM messages WHERE task=?", a), [])
        c, _ = tasks.create_task("Hello", chat=True)
        self.assertNotIn("Ana", self.do("Hi")["prompt"])
        core.sql("UPDATE tasks SET finished=? WHERE id=?", time.time() - 90_000, c)
        tasks.housekeeping()
        self.refused("no_task", tasks.find_task, c)

    def test_delete_project(self):
        self.connect()
        tasks.create_task("x", "site")
        t = self.connect()
        schedules.create_schedule("y", "daily", "08:00", project="site")
        tasks.delete_project(projects.find("site")["id"])
        self.assertTrue(workers.heartbeat("pc", t["id"], ""))
        workers.report("pc", t["id"], "done", "late")
        for table in ("tasks", "history", "schedules", "projects"):
            self.assertEqual(core.sql(f"SELECT * FROM {table}"), [], table)
