"""Sharing a project: off by default, only what was shared, and on the guest's own side."""
import unittest
from io import BytesIO

import common  # noqa: F401  (first: sets the paths)
import attachments
import core
import people
import projects
import sharing
import spec
import tasks
import workers
from test_people import MARK, People


class Sharing(People):
    def setUp(self):
        super().setUp()
        self.ana = self.sign("Ana")[2]
        self.bruno, self.carla = self.newcomer(self.ana, "Bruno"), self.newcomer(self.ana, "Carla")
        self.b = people.by_name("Bruno")["id"]
        with core.acting(1):
            self.projects = [core.insert("INSERT INTO projects(name,repo,context,created) VALUES(?,?,?,1)", n, "https://github.com/ana/" + n, f"{MARK} context of {n}")
                             for n in ("open", "closed")]
            for p in self.projects:
                spec.accept(p, f"{MARK} spec {p}")
            core.sql("INSERT INTO providers VALUES('openrouter','http://127.0.0.1:1/','ana-key')")
            workers.next_task("ana pc", [{"name": "site", "edit": True, "share": True}], ["claude"])

    def share(self, role):
        self.assertEqual(self.ask(self.ana, "/api/share", {"id": self.projects[0], "name": "bruno", "role": role})[0], 200)
        return self.ask(self.bruno, "/api/state")[1]["shared"][0]["id"]

    def bruno_works(self):
        """His own computer does the work."""
        with core.acting(self.b):
            t = workers.next_task("bruno pc", [], ["claude"])
            workers.report("bruno pc", t["id"], "done", "the answer")
            while (more := workers.next_task("bruno pc", [], ["claude"])):  # the quality check
                workers.report("bruno pc", more["id"], "done", "OK")
            sharing.deliver()
        return t

    def test_off_until_shared(self):
        self.assertEqual(self.ask(self.bruno, "/api/state")[1]["shared"], [])
        self.assertEqual(self.ask(self.ana, f"/api/project/{self.projects[0]}")[1]["guests"], [])
        self.assertEqual(self.ask(self.ana, "/api/share", {"id": self.projects[0], "name": "Nobody"})[1]["code"], "no_person")

    def test_only_see(self):
        s = self.share("see")
        seen = self.ask(self.bruno, f"/api/shared/{s}")[1]
        self.assertIn("context of open", seen["context"])
        self.assertEqual(self.ask(self.bruno, "/api/shared/ask", {"id": s, "prompt": "x"})[1]["code"], "only_see")
        self.assertEqual(self.ask(self.carla, f"/api/shared/{s}")[0], 404)
        self.assertEqual(self.ask(self.carla, "/api/shared/ask", {"id": s, "prompt": "x"})[1]["code"], "no_project")
        self.ask(self.carla, "/api/shared/leave", {"id": s})  # not hers to leave
        self.assertEqual(self.ask(self.bruno, f"/api/shared/{s}")[0], 200)
        with core.acting(1):
            ids = {h["project_id"]: h["id"] for h in core.sql("SELECT * FROM history")}
        self.assertEqual(self.ask(self.bruno, f"/api/shared/{s}/{ids[self.projects[0]]}")[0], 200)
        self.assertEqual(self.ask(self.bruno, f"/api/shared/{s}/{ids[self.projects[1]]}")[0], 404)  # the other project stays closed
        everything = str([self.ask(self.bruno, p) for p in ("/api/state", f"/api/shared/{s}", f"/api/shared/{s}?before=99")])
        for private in ("ana-key", "ana pc", "of closed", "task_id"):
            self.assertNotIn(private, everything)

    def test_a_request_runs_on_the_guests_side(self):
        s = self.share("ask")
        with core.acting(self.b):
            workers.next_task("bruno pc", [], ["claude"])
        self.assertEqual(self.ask(self.bruno, "/api/shared/ask", {"id": s, "prompt": "What is missing?", "project": "site", "computer": "ana pc", "edit": True})[0], 200)
        with core.acting(1):
            self.assertEqual(core.sql("SELECT * FROM tasks"), [])
        t = self.bruno_works()
        self.assertIn("context of open", t["prompt"])
        self.assertIsNone(t["project"])
        history = self.ask(self.ana, f"/api/project/{self.projects[0]}")[1]["history"]
        self.assertEqual([(h["kind"], h["author"], h["text"]) for h in history[:2]], [("answer", "Claude", "the answer"), ("request", "Bruno", "What is missing?")])
        with core.acting(1):
            self.assertIn("Bruno] What is missing?", projects.context_for(projects.by_id(self.projects[0]), "what is missing"))
            self.assertEqual(core.one("SELECT COUNT(*) n FROM usage")["n"], 0)  # nothing on her bill
        with core.acting(self.b):
            sharing.deliver()  # once only
        self.assertEqual(len(self.ask(self.ana, f"/api/project/{self.projects[0]}")[1]["history"]), len(history))

    def test_a_file_stays_with_the_guest(self):
        s = self.share("ask")
        with core.acting(self.b):
            workers.next_task("bruno pc", [], ["claude"])
            f = attachments.receive(BytesIO(b"private numbers"), 15, "dados.txt")["id"]
        self.assertEqual(self.ask(self.bruno, "/api/shared/ask", {"id": s, "prompt": "Sum", "attached": [f]})[0], 200)
        self.assertIn("private numbers", self.bruno_works()["prompt"])
        page = self.ask(self.ana, f"/api/project/{self.projects[0]}")[1]
        self.assertEqual(page["history"][1]["text"], "Sum\n[dados.txt]")
        self.assertNotIn("private numbers", str(page))
        self.assertEqual(self.ask(self.ana, f"/api/file/{f}")[0], 404)

    def test_stopping(self):
        s = self.share("ask")
        with core.acting(self.b):
            workers.next_task("bruno pc", [], ["claude"])
        self.ask(self.bruno, "/api/shared/ask", {"id": s, "prompt": "late"})
        self.assertEqual(self.ask(self.ana, "/api/share/remove", {"id": self.projects[0], "person": self.b})[0], 200)
        self.assertEqual(self.ask(self.bruno, f"/api/shared/{s}")[0], 404)
        self.bruno_works()  # an answer that arrives later does not get in
        self.assertNotIn("late", str(self.ask(self.ana, f"/api/project/{self.projects[0]}")[1]))
        s = self.share("ask")
        self.ask(self.bruno, "/api/shared/leave", {"id": s})
        self.assertEqual(self.ask(self.bruno, "/api/state")[1]["shared"], [])
        self.share("see")
        with core.acting(1):
            tasks.delete_project(self.projects[0])
        self.assertEqual(self.ask(self.bruno, "/api/state")[1]["shared"], [])


if __name__ == "__main__":
    unittest.main()
