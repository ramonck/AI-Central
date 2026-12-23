"""The free checks on the computer: what changed, broken syntax, the project's tests, places to read."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import common  # noqa: F401
import checks
import commands
import project
import worker
from test_edits import block


class Checks(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        (self.root / "a.py").write_text("x = 1\n")
        (self.root / "b.txt").write_text("b\n")
        for args in (["init", "-q"], ["add", "."], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "1"]):
            subprocess.run(["git", *args], cwd=self.root, check=True)

    def test_only_what_the_ai_changed(self):
        (self.root / "b.txt").write_text("owner's unsaved work\n")
        (self.root / "mine.txt").write_text("mine\n")
        before = checks.snapshot(self.root)
        self.assertEqual(checks.changes(self.root, before), ([], ""))
        (self.root / "a.py").write_text("x = (\n")
        (self.root / "new.py").write_text("password = 'abcdef123'\n")
        (self.root / ".env").write_text("TOPSECRET\n")
        names, diff = checks.changes(self.root, before)
        self.assertEqual(names, ["a.py", "new.py"])
        self.assertIn("+x = (", diff)
        for bad in ("TOPSECRET", "abcdef123", "unsaved", "mine"):
            self.assertNotIn(bad, diff)
        self.assertIn("a.py is broken", checks.syntax(self.root, before, names))
        self.assertEqual((self.root / "b.txt").read_text(), "owner's unsaved work\n")
        self.assertEqual(subprocess.run(["git", "stash", "list"], cwd=self.root, capture_output=True).stdout, b"")

    def apply(self, new, **config):
        c = {"projects": {"p": {"folder": self.root, "edit": True, "share": True, **config}}}
        t = {"id": 1, "via": "apply", "project": "p", "edit": True, "prompt": block("a.py", "x = 1\n", new), "level": "simple"}
        status, _, _, _, found = worker.execute(None, c, {}, t)
        return status, found

    def test_project_tests_run(self):
        command = f'"{sys.executable}" -c "import a; assert a.x == 2, a.x"'
        status, found = self.apply("x = 3\n", check=command)
        self.assertEqual((status, found["tested"]), ("done", False))
        self.assertIn("AssertionError: 3", found["problems"])
        (self.root / "a.py").write_text("x = 1\n")
        status, found = self.apply("x = 2\n", check=command)
        self.assertEqual((status, found["tested"], found["problems"]), ("done", True, ""))

    def test_rejected_edits_say_why(self):
        t = {"id": 1, "via": "apply", "project": "p", "edit": True, "prompt": block("a.py", "gone\n", "y\n"), "level": "simple"}
        c = {"projects": {"p": {"folder": self.root, "edit": True, "share": True}}}
        status, _, _, _, found = worker.execute(None, c, {}, t)
        self.assertEqual(status, "failed")
        self.assertIn("not found", found["problems"])

    def test_heavy_files_and_places(self):
        (self.root / "yarn.lock").write_text("payment\n")
        (self.root / "app.log").write_text("payment\n")
        (self.root / "z.py").write_text("def unrelated(): pass\n")
        self.assertEqual(project.list_files(self.root), ["a.py", "b.txt", "z.py"])
        places = project.real_places(self.root, "Sure:\n- `z.py`: does it\n- ghost.py: no\n- z.py again")
        self.assertEqual(places, [("z.py", "z.py`: does it")])
        text = project.excerpts(self.root, 5000, "payment", places=["z.py"])
        self.assertIn("=== z.py ===", text)
        self.assertNotIn("=== a.py ===", text)

    def test_private_project_never_asks_an_api_to_locate(self):
        class Server:
            def call(self, *_):
                raise AssertionError("the map left the computer")
        (self.root / "big.txt").write_text("x" * 200_000)
        p = {"folder": self.root, "share": False}
        self.assertEqual(worker.locate(Server(), {}, {}, {"id": 1, "prompt": "x", "locator": {"via": "api"}}, p), ([], 0))

    def test_thinking_is_limited(self):
        a = commands.claude_command("claude", False, False, "haiku", False, "simple", commands.LOCATE)
        self.assertEqual(a[a.index("--effort") + 1], "low")
        self.assertEqual(a[a.index("--system-prompt") + 1], commands.LOCATE)
        self.assertEqual(a[a.index("--tools") + 1], "")


if __name__ == "__main__":
    unittest.main()
