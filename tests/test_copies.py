"""Several AIs on one project at the same time: each in its own copy, nothing overwritten, everything can be undone."""
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

import common  # noqa: F401
import copies
import job
from test_edits import block


class Copies(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "project"
        self.root.mkdir()
        (self.root / "a.py").write_text("one = 1\n\n\n\n\n\n\n\ntwo = 2\n")
        (self.root / "b.py").write_text("def kept(): pass\n")
        (self.root / "test_a.py").write_text("import a\n")
        (self.root / ".gitignore").write_text("node_modules\n")
        self.git("init", "-q")
        self.git("add", ".")
        self.git("-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "1")

    def git(self, *args):
        return subprocess.run(["git", *args], cwd=self.root, check=True, capture_output=True, text=True).stdout

    def copy(self):
        c = copies.Copy(self.root)
        self.addCleanup(c.close)
        return c

    def test_two_at_once(self):
        (self.root / "b.py").write_text("def kept(): return 'unsaved work of the owner'\n")
        (self.root / "mine.txt").write_text("new file of the owner\n")
        (self.root / ".env").write_text("KEY=secret\n")
        state = self.git("status", "--porcelain"), self.git("log", "--format=%H"), self.git("diff", "--cached")
        one, two, three = self.copy(), self.copy(), self.copy()
        self.assertEqual((one.place / "mine.txt").read_text(), "new file of the owner\n")
        self.assertIn("unsaved", (one.place / "b.py").read_text())
        self.assertFalse((one.place / ".env").exists())
        (one.place / "a.py").write_text((one.place / "a.py").read_text().replace("one = 1", "one = 10"))
        (two.place / "a.py").write_text((two.place / "a.py").read_text().replace("two = 2", "two = 20"))
        (two.place / "new.py").write_text("x = 1\n")
        (three.place / "a.py").write_text((three.place / "a.py").read_text().replace("one = 1", "one = 99"))
        self.assertEqual(self.git("status", "--porcelain"), state[0])  # nothing changed until each one delivers
        self.assertEqual(one.finish()[0], ["a.py"])
        self.assertEqual(two.finish()[0], ["a.py", "new.py"])
        three.finish()
        self.assertTrue(one.deliver())
        self.assertTrue(two.deliver())
        self.assertFalse(three.deliver())  # the same line: it must start again, not overwrite
        text = (self.root / "a.py").read_text()
        self.assertTrue("one = 10\n" in text and "two = 20\n" in text)
        self.assertIn("unsaved", (self.root / "b.py").read_text())
        self.assertEqual((self.git("log", "--format=%H"), self.git("diff", "--cached"), self.git("stash", "list")), (*state[1:], ""))

    def test_undo(self):
        for n in range(2):  # the work and one correction
            c = self.copy()
            (c.place / "a.py").write_text(f"one = {n + 5}\n")
            (c.place / "b.py").unlink(missing_ok=True)
            c.finish()
            self.assertTrue(c.deliver())
            c.remember(7)
        self.assertFalse((self.root / "b.py").exists())
        self.assertTrue(copies.undo(self.root, [7]))
        self.assertEqual(self.git("status", "--porcelain"), "")
        self.assertFalse(copies.undo(self.root, [7]))  # only once
        c = self.copy()
        (c.place / "b.py").write_text("x = 1\n")
        c.finish()
        c.deliver()
        c.remember(8)
        (self.root / "b.py").write_text("x = 'the owner went on from here'\n")
        self.assertFalse(copies.undo(self.root, [8]))
        self.assertIn("owner", (self.root / "b.py").read_text())

    def test_repository_without_commits(self):
        with tempfile.TemporaryDirectory() as d:
            subprocess.run(["git", "init", "-q", d], check=True)
            Path(d, "x.txt").write_text("x\n")
            c = copies.Copy(Path(d))
            (c.place / "x.txt").write_text("y\n")
            c.finish()
            self.assertTrue(c.deliver())
            c.close()
            self.assertEqual(Path(d, "x.txt").read_text(), "y\n")

    def execute(self, edits, check="", **more):
        c = {"projects": {"p": {"folder": self.root, "edit": True, "share": True, "check": check}}}
        t = {"id": 1, "via": "apply", "project": "p", "edit": True, "prompt": edits, "level": "simple", **more}
        status, _, _, _, found = job.execute(None, c, {}, t)
        return status, found.get("problems")

    def test_optimization_never_loses_code(self):
        move = {"rules": {"move": True}}
        status, why = self.execute(block("b.py", "def kept(): pass\n", "x = 1\n"), **move)
        self.assertEqual(status, "failed")
        self.assertIn("kept", why)
        status, why = self.execute(block("test_a.py", "import a\n", "\n"), **move)
        self.assertIn("Do not change tests", why)
        status, why = self.execute(block("b.py", "def kept(): pass\n", "def kept(): return 1\n"), rules={"only": ["AGENTS.md"]})
        self.assertIn("Change only AGENTS.md", why)
        fails = f'"{sys.executable}" -c "import b; assert b.kept() is None"'
        status, why = self.execute(block("b.py", "def kept(): pass\n", "def kept(): return 1\n"), fails, **move)
        self.assertIn("tests failed", why)
        self.assertEqual(self.git("status", "--porcelain").replace("?? __pycache__/\n", ""), "")  # all of it was taken back
        status, why = self.execute(block("b.py", "def kept(): pass\n", "from c import kept\n") + block("c.py", "", "def kept(): pass\n"), fails, **move)
        self.assertEqual((status, why), ("done", ""))

    def test_many_at_the_same_time(self):
        found = {}
        def one(n):
            found[n] = self.execute(block(f"n{n}.py", "", f"n = {n}\n"), f'"{sys.executable}" -c "import a"', id=n)
        threads = [threading.Thread(target=one, args=(n,)) for n in range(1, 6)]
        began = time.time()
        for x in threads:
            x.start()
        for x in threads:
            x.join()
        self.assertEqual(found, {n: ("done", "") for n in range(1, 6)})
        self.assertEqual([(self.root / f"n{n}.py").read_text() for n in range(1, 6)], [f"n = {n}\n" for n in range(1, 6)])
        self.assertLess(time.time() - began, 60)


if __name__ == "__main__":
    unittest.main()
