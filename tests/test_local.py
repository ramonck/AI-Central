"""Skynet whole on one computer: the installer without a server, the door without a password, and what stays closed."""
import contextlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

import common
import connect
import core
import pairing
import people
import push
import routes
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


class Questions(unittest.TestCase):
    def run_with(self, call, *arguments, **fakes):
        import install
        with mock.patch.multiple(install, **fakes), contextlib.redirect_stdout(io.StringIO()):
            return getattr(install, call)(*arguments)

    def test_a_failed_sign_in_is_offered_once_more(self):
        tried, asked = [], []
        self.run_with("connect_ais", NAMES={"claude": "Claude"}, find=lambda name: "claude", no_plan=lambda *_: False, signed_in=lambda *_: False,
                      yes=lambda key, *_: asked.append(key) or True, sign_in=lambda *a: tried.append(a))
        self.assertEqual((asked, len(tried)), (["have", "retry"], 2))

    def test_an_account_without_a_plan_is_told_so_and_left(self):
        for known, browser in ([True], 0), ([False, True, True], 1):  # signed in before, or just now
            said, tried, known = [], [], iter(known)
            self.run_with("connect_ais", NAMES={"muse": "Muse Code"}, find=lambda name: "muse", no_plan=lambda *_: next(known), signed_in=lambda *_: False,
                          yes=lambda key, *_: said.append(key) or True, say=lambda key, *_: said.append(key) or key, sign_in=lambda *a: tried.append(a))
            self.assertEqual((said.count("no_plan"), "retry" in said, len(tried)), (1, False, browser))

    def test_the_folder_window_opens_once(self):
        for chosen in "", str(Path.home()), str(Path.home() / "Documents"), str(common.ROOT):
            opened, c = [], {"projects": {}}
            self.run_with("ask_project", c, pick_folder=lambda: opened.append(1) or chosen, yes=lambda *_: False)
            self.assertEqual((len(opened), len(c["projects"])), (1, chosen == str(common.ROOT)))

    def test_a_chosen_folder_survives_a_closed_window(self):
        def closed(*_):
            raise EOFError
        for before in {}, {"site": {"folder": common.ROOT.as_posix(), "edit": True, "web": True, "share": True}}:
            c, written = {"projects": dict(before)}, []
            with self.assertRaises(EOFError):
                self.run_with("ask_project", c, pick_folder=lambda: str(common.ROOT), yes=closed, CONFIG=common.ROOT / "README.md", write=lambda c: written.append(json.dumps(c)))
            (project,) = json.loads(written[0])["projects"].values()
            self.assertEqual((project["folder"], project["edit"]), (common.ROOT.as_posix(), bool(before)))  # what was allowed before stays

    def test_muse_asks_about_its_own_plan_before_the_browser(self):
        asked = []
        self.run_with("connect_ais", NAMES={"claude": "Claude", "muse": "Muse Code"}, find=lambda name: None, only_app=lambda _: False,
                      yes=lambda key, *_: asked.append(key), install_program=lambda _: self.fail("installed"))
        self.assertEqual(asked, ["have", "have_muse"])

    def test_online_before_the_last_question(self):
        saved, asked = [], []
        self.run_with("setup", settings=lambda: {"server": "https://example.test"}, hello=lambda _: True, ask_connection=lambda c: c.update(token="t"),
                      save=lambda c: saved.append(dict(c)), connect_ais=lambda: asked.append(len(saved)), ask_project=lambda p: None,
                      add_icon=lambda: None, open_page=lambda: None)
        self.assertEqual((asked, saved[0]["token"], len(saved)), ([1], "t", 2))


class Connecting(common.Base):
    """A computer meets a server that already exists."""

    same = False

    def setUp(self):
        super().setUp()
        pairing.waiting.clear()
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), routes.WebHandler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.address = f"http://127.0.0.1:{self.server.server_port}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def approve(self, address):
        code = address.split("#connect=")[1]
        with core.acting(1):
            self.assertEqual(pairing.see({"code": code}), {"name": "mac", "known": True})
            pairing.approve({"code": code, "replace": self.same})
        self.refused("expired", pairing.approve, {"code": code})  # once

    def test_one_click_instead_of_a_token(self):
        people.new_token("mac")
        with mock.patch.object(connect.webbrowser, "open", self.approve), mock.patch("builtins.print"):
            token, name = connect.pair(self.address, "mac")
        self.assertEqual(name, "mac-2")  # the other computer of that name goes on working
        self.assertEqual(people.token_owner(token, "computer"), (1, "mac-2"))
        self.assertIsNone(connect.problem(self.address, token))
        self.assertEqual(pairing.waiting, {})

    def test_the_same_computer_again_takes_its_old_place(self):
        old, self.same = people.new_token("mac"), True
        with mock.patch.object(connect.webbrowser, "open", self.approve), mock.patch("builtins.print"):
            token, name = connect.pair(self.address, "mac")
        self.assertEqual((name, people.token_owner(token, "computer"), people.token_owner(old, "computer")), ("mac", (1, "mac"), None))
        self.assertEqual([t["name"] for t in people.me()["tokens"]], ["mac"])

    def test_nothing_without_approval(self):
        claim = "c" * 40
        code = connect.post(self.address, "pair", {"name": "mac", "claim": claim})["code"]
        self.assertEqual(connect.post(self.address, "paired", {"code": code, "claim": claim}), {"token": None})
        self.refused("expired", pairing.collect, {"code": code, "claim": "d" * 40})  # another computer
        with core.acting(1):
            pairing.approve({"code": code})
        self.refused("expired", pairing.collect, {"code": code, "claim": "d" * 40})
        pairing.waiting[code]["ends"] = 0
        self.refused("expired", pairing.collect, {"code": code, "claim": claim})
        for _ in range(pairing.MOST):
            pairing.ask({"name": "x", "claim": claim})
        self.refused("too_many", pairing.ask, {"name": "x", "claim": claim})

    def test_finds_the_server_in_the_network(self):
        peers = {"a": {"DNSName": "printer.net.ts.net.", "Online": True}, "b": {"DNSName": "skynet.net.ts.net.", "Online": True},
                 "c": {"DNSName": "phone.net.ts.net.", "Online": True, "OS": "iOS"}, "d": {"DNSName": "off.net.ts.net.", "Online": False}}
        asked = []
        said = mock.Mock(stdout=json.dumps({"Peer": peers}).encode())
        with mock.patch.object(connect.shutil, "which", return_value="tailscale"), mock.patch.object(connect.subprocess, "run", return_value=said), \
                mock.patch.object(connect, "hello", lambda a, t: asked.append(a) or "skynet" in a):
            self.assertEqual(connect.nearby(), ["https://skynet.net.ts.net"])
        self.assertEqual(sorted(asked), ["https://printer.net.ts.net", "https://skynet.net.ts.net"])
        self.assertTrue(connect.hello(self.address))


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
