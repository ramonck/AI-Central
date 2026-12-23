"""Coming from another AI: about the person, conversations, a copy to take away."""
import shutil
import subprocess
import time
import unittest

from common import ROOT, Base
import core
import history
import moving
import projects
import tasks


class Moving(Base):
    def setUp(self):
        super().setUp()
        self.connect()
        self.id = projects.ensure("site")["id"]

    def chat(self, text, at=1_700_000_000):
        return {"text": text, "at": at}

    def test_about_goes_with_requests_and_is_encrypted(self):
        moving.save_about("I am a dentist. My key is sk-ant-api03-" + "a" * 40)
        context = lambda **o: self.task(tasks.create_task("Write a text", **o)[0])["context"]
        self.assertIn("dentist", context())
        self.assertNotIn("sk-ant", context())
        self.assertTrue(context().endswith("Request:\n"))
        self.assertIn("dentist", context(project="site", origin="schedule"))
        self.assertFalse(context(origin="channel"))
        self.assertIn("dentist", context(project="site", origin="creation", purpose="create", step="spec"))
        self.assertNotIn("dentist", context(project="site", origin="creation", purpose="create", step="build"))
        first, _ = tasks.create_task("First", project="site")
        self.assertTrue(context(parent=first).endswith("New request:\n"))
        self.assertIs(type(core.db.execute("SELECT text FROM about").fetchone()[0]), bytes)
        self.refused("about_long", moving.save_about, "x" * 3001)
        moving.save_about(" ")
        self.assertFalse(context())

    def test_brought_conversations_are_found_later_and_never_twice(self):
        chats = [self.chat("Bakery logo\n\nOwner: which colour for the bakery?\n\nAnswer: terracotta"), self.chat("Trip\n\nOwner: Lisbon\n\nAnswer: spring", 1_700_000_001)]
        self.assertEqual(moving.bring(self.id, "Claude", chats), {"added": 2, "repeated": 0})
        self.assertEqual(moving.bring(self.id, "Claude", chats), {"added": 0, "repeated": 2})
        found = history.recall(self.id, "what colour did we choose for the bakery?", newest=True)
        self.assertIn("terracotta", found)
        self.assertNotIn("Lisbon", found)  # brought later is not the same as said last
        self.assertIs(type(core.db.execute("SELECT text FROM history").fetchone()[0]), bytes)

    def test_brought_is_checked(self):
        for bad in ([], "x", [{"text": "x"}], [self.chat("")], [self.chat("x" * 20_001)], [self.chat("x", True)], [self.chat("x", time.time() * 1000)], [self.chat("x", float("nan"))]):
            self.refused("bad_request", moving.bring, self.id, "Claude", bad)
        self.refused("bad_request", moving.bring, self.id, "Other", [self.chat("x")])
        self.refused("no_project", moving.bring, 999, "Claude", [self.chat("x")])
        for i in range(6):
            moving.bring(self.id, "ChatGPT", [self.chat("x", i * 50 + j) for j in range(50)])
        self.refused("brought_full", moving.bring, self.id, "ChatGPT", [self.chat("x", 999)])

    def test_take_everything_away(self):
        projects.save(self.id, "site", "A bakery")
        moving.bring(self.id, "Claude", [self.chat("Old talk")])
        history.remember(self.id, "answer", "Claude", "New answer")
        text = "".join(moving.take(self.id))
        self.assertTrue(text.startswith("# site\n"))
        self.assertIn("A bakery", text)
        self.assertLess(text.index("Old talk"), text.index("New answer"))

    @unittest.skipUnless(shutil.which("node"), "needs node")
    def test_export_files(self):
        """The page reads the export files of Claude and ChatGPT by itself."""
        done = subprocess.run(["node", str(ROOT / "tests" / "chats.test.js")], capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)


if __name__ == "__main__":
    unittest.main()
