"""Skynet whole on one computer: the installer without a server, the door without a password, and what stays closed."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import common
import core
import people
import push
import vault

NAME = "SkynetLocalTest"
FAKE = '''import json, sys
if sys.argv[1:] == ["auth", "status"]:
    print(json.dumps({"loggedIn": True, "authMethod": "claude.ai"}))
else:
    sys.stdin.read()
    print(json.dumps({"type": "result", "result": "Hello from the fake AI", "usage": {"input_tokens": 1}}))
'''


class Install(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp())
        programs, self.opened = self.temp / "bin", self.temp / "opened"
        programs.mkdir()
        (programs / "fake.py").write_text(FAKE, "utf-8")
        (programs / "browser.py").write_text(f"import sys\nopen({str(self.opened)!r}, 'w').write(sys.argv[1])\n", "utf-8")
        if os.name == "nt":
            (programs / "claude.cmd").write_text(f'@"{sys.executable}" "%~dp0fake.py" %*\n')
        else:
            (programs / "claude").write_text(f'#!/bin/sh\nexec "{sys.executable}" "{programs}/fake.py" "$@"\n')
            (programs / "claude").chmod(0o755)
        self.env = {k: v for k, v in os.environ.items() if k not in ("SKYNET_DB", "SKYNET_KEY")}
        self.env.update(PATH=f"{programs}{os.pathsep}{os.environ['PATH']}", LANG="en_US.UTF-8", LC_ALL="", SKYNET_NAME=NAME,
                        BROWSER=f'"{Path(sys.executable).as_posix()}" "{(programs / "browser.py").as_posix()}" %s')
        self.home = Path(os.environ["LOCALAPPDATA"], NAME) if os.name == "nt" else Path.home() / f".{NAME.lower()}"

    def tearDown(self):
        self.run_installer("uninstall", answers="y")
        shutil.rmtree(self.temp, ignore_errors=True)

    def run_installer(self, *command, answers="n\nn\nn\n"):
        r = subprocess.run([sys.executable, str(common.ROOT / "computer" / "install.py"), *command], input=answers, env=self.env, capture_output=True, text=True, timeout=180)
        return r.stdout + r.stderr

    def call(self, path, data=None, cookie="", host=None):
        headers = {"X-Central": "1", "Origin": self.address, "Cookie": cookie, **({"Host": host} if host else {})}
        r = urllib.request.Request(self.address + path, None if data is None else json.dumps(data).encode(), headers)
        try:
            with urllib.request.urlopen(r, timeout=20) as f:
                return f.status, json.load(f), f.headers.get("Set-Cookie") or ""
        except urllib.error.HTTPError as e:
            return e.code, json.load(e), ""

    def enter(self):
        self.address, code = self.opened.read_text().split("/#open=")
        status, _, cookie = self.call("/api/open", {"code": code})
        self.assertEqual(status, 200)
        return code, cookie

    def test_life_without_a_server(self):
        out = self.run_installer("setup")
        for text in ("Claude: connected", "Skynet is running", "Ready"):
            self.assertIn(text, out)
        code, cookie = self.enter()
        self.assertNotIn("Secure", cookie)  # Safari would refuse it without HTTPS
        self.assertIn("HttpOnly", cookie)
        cookie = cookie.split(";")[0]
        self.assertEqual(self.call("/api/open", {"code": code})[0], 401)  # it worked once
        self.assertEqual(self.call("/api/state")[0], 401)
        self.assertEqual(self.call("/api/state", cookie=cookie, host="evil.example:8788")[0], 403)  # another site under its own name
        self.assertEqual(self.call("/api/window", {"what": "uninstall"}, cookie)[0], 400)
        self.assertTrue(self.call("/api/state", cookie=cookie)[1]["me"]["local"])

        done = lambda: [t["status"] for t in self.call("/api/state", cookie=cookie)[1]["tasks"]] == ["done"]
        ready = lambda: self.call("/api/state", cookie=cookie)[1]["computers"]
        self.assertTrue(self.until(ready))
        self.assertEqual(self.call("/api/task", {"prompt": "Say hello"}, cookie)[0], 200)
        self.assertTrue(self.until(done), (self.home / "log.txt").read_text("utf-8"))

        # a new installation over this one, and the icon, keep everything
        self.run_installer("setup")
        self.assertTrue(done())
        self.opened.unlink()
        self.run_installer("open")
        self.enter()

        # uninstalling keeps the history unless its owner says otherwise
        self.assertIn("still here", self.run_installer("uninstall", answers="n"))
        self.assertEqual({f.name for f in self.home.iterdir()}, {"data", "history.key"})
        self.run_installer("setup")
        self.assertTrue(done())
        self.run_installer("uninstall", answers="y")
        self.assertFalse(self.home.exists())

    def until(self, condition, seconds=40):
        import background
        return background.wait_for(condition, seconds)


class Pieces(common.Base):
    def test_door_only_on_the_same_machine(self):
        code = people.door()
        self.assertIsNone(people.enter(code))  # a server never opens this way
        with mock.patch.object(core, "LOCAL", True):
            self.assertIsNone(people.enter("wrong"))
            self.assertEqual(people.enter(code)["id"], 1)
            self.assertIsNone(people.enter(code))
            old = people.door()
            people.rows("UPDATE doors SET ends=1")
            self.assertIsNone(people.enter(old))

    def test_clock_of_the_machine(self):
        now, clock = datetime.now(timezone.utc), core.Clock()
        for day in range(0, 366, 5):
            at = now + timedelta(days=day)
            self.assertEqual(at.astimezone(clock).timestamp(), at.timestamp())
            self.assertEqual(at.astimezone(clock).replace(tzinfo=None), at.astimezone().replace(tzinfo=None))

    def test_both_ways_to_encrypt_agree(self):
        try:
            import sealing  # noqa: F401
        except ImportError:
            self.skipTest("the cryptography package is only in the Python of docs/install.sh")
        if not vault.library():
            self.skipTest("this Python has only one way")
        first, public = vault.seal("olá"), push.public_key()
        with mock.patch.object(vault, "_crypto", False):
            self.assertEqual((vault.unseal(first), push.public_key(), len(push.sign(b"x"))), ("olá", public, 64))
            self.assertEqual(vault.unseal(first[:-1] + b"?"), vault.DAMAGED)
            second = vault.seal("tchau")
        self.assertEqual(vault.unseal(second), "tchau")


if __name__ == "__main__":
    unittest.main()
