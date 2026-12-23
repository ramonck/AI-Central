import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import common  # noqa: F401
import commands
import job
import project
import run
import worker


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

    def test_a_folder_opens_to_changes_when_git_arrives(self):
        with tempfile.TemporaryDirectory() as d:
            projects = {"site": {"folder": d, "edit": False, "share": True, "why": "git"}, "notes": {"folder": d, "edit": False, "share": True, "why": ""}}
            with mock.patch.object(project, "git_program", return_value=None):
                self.assertFalse(worker.look_again(projects))
            with mock.patch.object(project, "git_program", return_value="git"):
                self.assertTrue(worker.look_again(projects))
                self.assertEqual((projects["site"]["edit"], projects["site"]["why"]), (False, "repository"))
                Path(d, ".git").mkdir()
                self.assertTrue(worker.look_again(projects))
                self.assertFalse(worker.look_again(projects))
            self.assertEqual([p["edit"] for p in projects.values()], [True, False])  # what its owner did not allow stays closed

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

    def test_pictures_reach_each_tool_without_opening_anything(self):
        class Server:
            def call(self, route, d, timeout=0):
                return {"picture": {"type": "image/png", "data": "AAEC"} if d["n"] < 2 else None}
        seen = []

        def run(server, c, t, cmd, folder, prompt):
            seen.append((cmd, prompt, [Path(a[8:]).read_bytes() for a in cmd if a.startswith("--image=")]))
            return "done", "ok", 1, None
        t = {"id": 1, "project": None, "edit": False, "web": False, "level": "simple", "prompt": "x", "pictures": True}
        c = {"projects": {}, "codex_off": commands.CODEX_OFF}
        with mock.patch.object(job, "run", run):
            for via in ("claude", "codex"):
                self.assertEqual(job.work(Server(), c, {"claude": "claude", "codex": "codex"}, dict(t, via=via), None)[0], "done")
        content = json.loads(seen[0][1])["message"]["content"]
        self.assertEqual([p["type"] for p in content], ["image", "image", "text"])
        self.assertIn("stream-json", seen[0][0][seen[0][0].index("--input-format") + 1])
        self.assertEqual(seen[0][0][seen[0][0].index("--tools") + 1], "")
        self.assertEqual((seen[1][1], seen[1][2]), ("x", [b"\0\1\2"] * 2))

    def test_codex_versions(self):
        """The Codex inside the ChatGPT app is often older than the newest one: only what both take may be used."""
        with tempfile.TemporaryDirectory() as d:
            command = commands.codex_command("codex", ["shell_tool"], Path(d, "i.md"), False, "medium")
            for new in ("--no-subagents", "--web-search", "--effort"):
                self.assertNotIn(new, command)
            for needed in ("--strict-config", "agents.enabled=false", 'web_search="disabled"', 'model_reasoning_effort="medium"'):
                self.assertIn(needed, command)
            self.assertIn('web_search="live"', commands.codex_command("codex", [], "i.md", True, "hard"))
            real, program = commands.subprocess.run, Path(d, "codex.py")

            def refuses(text):
                program.write_text(f"import sys; assert not sys.stdin.read(); sys.stderr.write({text!r}); sys.exit(1)", "utf-8")
                with mock.patch.object(commands.subprocess, "run", lambda cmd, **k: real([sys.executable, str(program)], **k)):
                    return commands.codex_refuses("codex", [])
            self.assertEqual(refuses("Warning: -c/--config is deprecated.\nNo prompt provided via stdin.\n"), "")
            self.assertIn("--new", refuses("error: unexpected argument '--new' found\n\nUsage: codex exec\n"))
            self.assertIn("agents", refuses("Error: unknown configuration field `agents.enabled` for -c/--config.\n"))
        self.assertEqual(commands.codex_refuses(str(Path(d, "gone")), []), "FileNotFoundError")

    def test_codex_searches_with_its_terminal_off(self):
        models = [{"slug": "newest", "tool_mode": "code_mode_only", "use_responses_lite": True}, {"slug": "older", "use_responses_lite": True}]
        with tempfile.TemporaryDirectory() as d:
            def look(text):
                with mock.patch.object(commands.subprocess, "run", lambda cmd, **k: mock.Mock(stdout=text)):
                    return commands.codex_search("codex", d)
            path = look(json.dumps({"models": models}))
            self.assertEqual(json.loads(path.read_text("utf-8"))["models"], [{"slug": "newest", "tool_mode": "direct", "use_responses_lite": False}, models[1]])
            for nothing in (json.dumps({"models": models[1:]}), "", "[]", "error: unrecognized subcommand"):
                self.assertIsNone(look(nothing))
            command = commands.codex_command("codex", commands.CODEX_OFF, "i.md", True, "simple", (), path)
        self.assertIn("model_catalog_json=" + json.dumps(str(path)), command)
        self.assertEqual(command[command.index("code_mode_host") - 1], "--disable")

    def test_an_answer_without_the_search_is_not_done(self):
        answer = {"type": "item.completed", "item": {"type": "agent_message", "text": "Python 3.9"}}
        search = {"type": "item.completed", "item": {"type": "web_search", "query": "python", "action": {"type": "search"}}}
        begun = {"type": "item.started", "item": {"type": "web_search", "query": "", "action": {"type": "other"}}}

        def ask(web, *events):
            code = "import sys; sys.stdin.read(); print(sys.argv[1])"
            t = {"id": 1, "via": "codex", "edit": False, "web": web}
            return run.run(None, {}, t, [sys.executable, "-c", code, "\n".join(map(json.dumps, events))], None, "x")
        self.assertEqual(ask(True, search, answer)[:2], ("done", "Python 3.9"))
        self.assertEqual(ask(False, answer)[:2], ("done", "Python 3.9"))
        status, text = ask(True, begun, answer)[:2]
        self.assertEqual(status, "failed")
        self.assertIn("without searching", text)
        self.assertIn("Python 3.9", text)

    def test_no_terminal(self):
        a = commands.claude_command("claude", True, False)
        self.assertNotIn("Bash", a[a.index("--tools") + 1])
        self.assertIn("--restricted", a)
        self.assertIn("shell_tool", commands.codex_command("codex", commands.CODEX_OFF, "i.md", False, "simple"))
