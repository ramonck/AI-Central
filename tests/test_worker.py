import os
import tempfile
import unittest
from pathlib import Path

import common  # noqa: F401
import commands
import project


class Worker(unittest.TestCase):
    def test_redact(self):
        text = project.redact("password=hunter2222 sk-abcdefghijklmnopqrstuv https://me:pw@host normal")
        for secret in ("hunter2222", "sk-abc", "me:pw"):
            self.assertNotIn(secret, text)
        self.assertIn("normal", text)

    def test_map_is_capped_relevant_and_skips_secrets(self):
        with tempfile.TemporaryDirectory() as d:
            for i in range(200):
                Path(d, f"module_{i}.py").write_text(f"def thing_{i}(): pass")
            Path(d, "zz_payment.py").write_text("def charge(): pass")
            Path(d, ".env").write_text("X=1")
            m = project.project_map(Path(d), 1000, "fix the payment")
        self.assertLess(len(m), 1100)
        self.assertIn("zz_payment.py: charge", m)
        self.assertNotIn(".env", m)

    def test_excerpts(self):
        with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as out:
            Path(out, "x.py").write_text("payment OUTSIDE")
            Path(d, "payment.py").write_text("api_key = 'abcdef123456'\ndef charge(): pass")
            Path(d, "other.py").write_text("nothing here")
            Path(d, ".env").write_text("payment=TOPSECRET")
            os.symlink(Path(out, "x.py"), Path(d, "payment_link.py"))
            e = project.excerpts(Path(d), 5000, "fix the payment")
        self.assertIn("def charge", e)
        for bad in ("abcdef123456", "OUTSIDE", "TOPSECRET", "nothing here"):
            self.assertNotIn(bad, e)

    def test_no_terminal(self):
        a = commands.claude_command("claude", True, False)
        self.assertNotIn("Bash", a[a.index("--tools") + 1])
        self.assertIn("--restricted", a)
        self.assertIn("shell_tool", commands.codex_command("codex", commands.CODEX_OFF, "i.md", False, "simple"))
