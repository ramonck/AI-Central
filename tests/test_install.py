"""The whole installer on the real system (Windows, Mac or Linux), under another name so it never touches a real installation."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path

import common
import commands
import core
import people
import routes
import tasks

NAME = "SkynetTest"
os.environ["SKYNET_NAME"] = NAME
import background as b  # noqa: E402

# stands in for Claude Code: answers, or works forever writing to a file
FAKE = '''import json, sys, time
json.dump(sys.argv[1:], open(r"%s", "w"))
prompt = sys.stdin.read()
while "forever" in prompt:
    open(r"%s", "a").write(".")
    time.sleep(0.1)
print(json.dumps({"type": "result", "result": "Hello from the fake AI", "usage": {"input_tokens": 1}}))
'''


class Install(common.Base):
    def setUp(self):
        super().setUp()
        self.temp = Path(tempfile.mkdtemp())
        self.beats, self.arguments, programs = self.temp / "beats", self.temp / "arguments", self.temp / "bin"
        programs.mkdir()
        (programs / "fake.py").write_text(FAKE % (self.arguments, self.beats), "utf-8")
        if b.WINDOWS:
            self.program = programs / "claude.cmd"
            self.program.write_text(f'@"{sys.executable}" "%~dp0fake.py" %*\n')
        else:
            self.program = programs / "claude"
            self.program.write_text(f'#!/bin/sh\nexec "{sys.executable}" "{programs}/fake.py" "$@"\n')
            self.program.chmod(0o755)
        self.source = self.temp / "computer"
        shutil.copytree(common.ROOT / "computer", self.source, ignore=shutil.ignore_patterns("config.json", "__pycache__"))
        (self.temp / "My site").mkdir()
        self.env = dict(os.environ, PATH=f"{programs}{os.pathsep}{os.environ['PATH']}", LANG="en_US.UTF-8", LC_ALL="")
        people.rows("INSERT INTO tokens VALUES(?,1,'pc','computer')", core.digest("good-token"))
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), routes.WebHandler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.install("uninstall")
        self.server.shutdown()
        self.server.server_close()
        shutil.rmtree(self.temp, ignore_errors=True)
        super().tearDown()

    def install(self, *command, answers=()):
        r = subprocess.run([sys.executable, str(self.source / "install.py"), *command], input="\n".join(answers) + "\n", env=self.env,
                           capture_output=True, text=True, timeout=120)
        return r.stdout + r.stderr

    def until(self, condition, seconds=30):
        self.assertTrue(b.wait_for(condition, seconds), (b.HOME / "log.txt").read_text() if b.HOME.exists() else "not installed")

    def test_life_cycle(self):
        out = self.install(answers=("http://example.com", "good-token", "y", self.url, "wrong", "y", self.url, "good-token",
                                    str(Path.home()), str(self.temp / "My site")))
        for text in ("must start with https", "rejected this token", "No folder was added", "Skynet is running", "Worker running. AIs: claude", "Projects: -", "Installed"):
            self.assertIn(text, out)  # the folder is asked once, so the second one was not read
        self.assertNotIn("good-token", out)
        out = self.install("folders", answers=(str(self.temp / "My site"), "n", "n", "n", ""))
        self.assertIn("My-site", out)
        self.assertNotIn("read-only", out)  # that was the choice
        if not b.WINDOWS:
            self.assertEqual(b.CONFIG.stat().st_mode & 0o777, 0o600)

        self.until(lambda: core.one("SELECT 1 FROM computers"))  # until then there is no AI to take a task
        tasks.create_task("Say hello")
        first = core.one("SELECT MAX(id) AS id FROM tasks")["id"]
        self.until(lambda: self.task(first)["status"] == "done")
        self.assertIn("fake AI", self.task(first)["result"])

        # stopping also ends an AI at work
        tasks.create_task("Work forever")
        self.until(self.beats.exists)
        self.assertIn("Stopped", self.install("stop"))
        self.assertIn("is stopped", self.install("status"))
        time.sleep(1)
        size = self.beats.stat().st_size
        time.sleep(1)
        self.assertEqual(self.beats.stat().st_size, size)

        # what the system does at login, then a second copy that must leave by itself
        self.login()
        self.until(b.running)
        second = subprocess.run([sys.executable, str(b.HOME / "background.py"), "run"], timeout=30)
        self.assertEqual(second.returncode, 0)
        self.assertIn("is running", self.install("status"))

        # changing settings: Enter keeps address, token and projects. What the log said before stays out of the answer
        with open(b.HOME / "log.txt", "a", encoding="utf-8") as f:
            f.write("Task #8: failed\n")
        out = self.install(answers=("3", "", "", ""))
        self.assertNotIn("Task #8", out)
        self.assertIn("Worker running", out)
        self.assertIn("Projects: My-site", out)
        self.assertIn("Installed", out)

        self.assertIn("Uninstalled", self.install("uninstall"))
        self.assertFalse(b.HOME.exists())
        self.assertFalse(self.autostart())
        self.assertIn("not installed", self.install("status"))

    def test_arguments_arrive_intact(self):
        """On Windows the AIs are .cmd files, where quotes and symbols could break."""
        for command in (commands.claude_command(str(self.program), True, True, "opus"),
                        commands.codex_command(str(self.program), ["shell_tool"], self.temp / "My site" / "i.md", True, "simple")):
            subprocess.run(command, input="hi", text=True, capture_output=True, timeout=30)
            self.assertEqual(json.loads(self.arguments.read_text()), command[1:])

    def autostart(self):
        if b.WINDOWS:
            r = subprocess.run(["reg", "query", "HKCU\\" + b.RUN_KEY, "/v", NAME], capture_output=True, text=True)
            return r.stdout.split("REG_SZ")[1].strip() if r.returncode == 0 else None
        return b.AGENT.exists() if b.MAC else b.DESKTOP.exists() and b.DESKTOP.read_text().split("Exec=")[1].strip()

    def login(self):
        self.assertTrue(self.autostart())
        if b.MAC:
            domain = f"gui/{os.getuid()}"
            b.launchctl("bootout", f"{domain}/{b.LABEL}")
            time.sleep(2)
            r = b.launchctl("bootstrap", domain, str(b.AGENT))
            self.assertEqual(r.returncode, 0, r.stderr)
        else:
            subprocess.Popen(self.autostart(), shell=not b.WINDOWS, env=self.env, start_new_session=not b.WINDOWS)


if __name__ == "__main__":
    unittest.main()
