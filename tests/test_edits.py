"""Edits written by AIs that cannot open files: what is applied and what is refused."""
import subprocess
import tempfile
import unittest
from pathlib import Path

import common  # noqa: F401
from edits import Rejected, apply_edits
from project import excerpts
from worker import execute


def block(name, old, new):
    return f"<<<<<<< {name}\n{old}=======\n{new}>>>>>>> end\n"


class Edits(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "site"
        self.root.mkdir()
        subprocess.run(["git", "init", "-q", str(self.root)], check=True)
        (self.root / "a.py").write_text("one\ntoken = get_token()\ntwo\ntwo\n")
        (self.root / "win.txt").write_bytes(b"x\r\ny\r\n")
        (self.root / ".env").write_text("KEY=1\n")

    def test_change_create_and_keep_secrets(self):
        self.assertIn("token = [redacted]", excerpts(self.root, 5000, "nothing in common", True))
        text = ("Done.\n```\n" + block("a.py", "one\ntoken = [redacted]\n", "ONE\ntoken = [redacted]\nnew\n") + "```\n"
                + block("lib/b.py", "", "hi\n") + block("win.txt", "y\n", "z\n"))
        out = apply_edits(self.root, text)
        self.assertEqual((self.root / "a.py").read_text(), "ONE\ntoken = get_token()\nnew\ntwo\ntwo\n")
        self.assertEqual((self.root / "lib/b.py").read_text(), "hi\n")
        self.assertEqual((self.root / "win.txt").read_bytes(), b"x\r\nz\r\n")
        self.assertIn("Files changed: a.py, lib/b.py, win.txt", out)
        self.assertTrue(out.startswith("Done."))

    def test_refused_and_nothing_written(self):
        outside = Path(self.temp.name) / "out"
        outside.mkdir()
        (self.root / "link").symlink_to(outside)
        (self.root / "file_link.py").symlink_to(self.root / "a.py")
        good = block("a.py", "one\n", "CHANGED\n")
        for bad in (block("../x.py", "", "a\n"), block("/tmp/x.py", "", "a\n"), block(".git/hooks/pre-commit", "", "a\n"), block(".env", "KEY=1\n", "a\n"),
                    block("link/x.py", "", "a\n"), block("file_link.py", "one\n", "a\n"), block("C:\\x.py", "", "a\n"), block("k.pem", "", "a\n"),
                    block(".github/workflows/x.yml", "", "a\n"), block("a.py", "", "a\n"), block("a.py", "two\n", "a\n"), block("a.py", "gone\n", "a\n"),
                    block("a.py", "two\n", "token = [redacted]\n"), block("none.py", "x\n", "y\n"), "<<<<<<< a.py\none\n=======\nx\n"):
            with self.assertRaises(Rejected, msg=bad):
                apply_edits(self.root, good + bad)
        self.assertTrue((self.root / "a.py").read_text().startswith("one\n"))
        self.assertEqual(list(outside.iterdir()), [])

    def test_this_computer_decides(self):
        task = {"id": 1, "via": "apply", "project": "site", "edit": True, "prompt": block("a.py", "one\n", "1\n"), "level": "simple"}
        for edit, share, status in ((False, True, "failed"), (True, False, "failed"), (True, True, "done")):
            c = {"projects": {"site": {"folder": self.root, "edit": edit, "share": share}}}
            self.assertEqual(execute(None, c, {}, task)[0], status)
        for c in ({"projects": {}}, {"projects": {"site": {"folder": self.root, "edit": False, "share": True}}}):
            self.assertEqual(execute(None, c, {}, dict(task, edit=False))[0], "failed")  # whatever the server claims


if __name__ == "__main__":
    unittest.main()
