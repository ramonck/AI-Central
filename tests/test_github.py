import io
import json
import re
import subprocess
import tarfile
import tempfile
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from common import Base
import core
import creation
import github
import job
import project
import projects
import spec
import tasks
import team
import waiting
import workers

KEY = "github_pat_" + "a" * 30
EDIT = "Done.\n<<<<<<< app.py\nprint('old')\n=======\nprint('new')\n>>>>>>>\n"


class FakeGitHub(BaseHTTPRequestHandler):
    """Enough of the API: one private repository, Ana/Shop, that KEY may change."""
    state = {}

    def log_message(self, *a):
        pass

    def answer(self, code, data=None, **headers):
        body = json.dumps(data).encode()
        self.send_response(code)
        for k, v in {"Content-Length": str(len(body)), **headers}.items():
            self.send_header(k.replace("_", "-"), v)
        self.end_headers()
        self.wfile.write(body)

    def handle_any(self):
        s, path = self.state, self.path
        size = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(size)) if size else None
        s["calls"].append((self.command, path, body))
        key = self.headers.get("Authorization")
        if key and key != "Bearer " + KEY:
            return self.answer(401)
        if path == "/user":
            return self.answer(200, {"login": "ana"})
        repo = {"full_name": "Ana/Shop", "private": True, "permissions": {"push": s["push"]}, "default_branch": "main"}
        if path.startswith("/user/repos"):
            return self.answer(200, [repo])
        if path == "/repos/open/source":
            return self.answer(200, {"full_name": "open/source", "private": False, "default_branch": "main"})
        if path.lower() == "/repos/ana/old":
            return self.answer(301, None, Location=github.API + "/repositories/7")
        if not key or not (path.lower().startswith("/repos/ana/shop") or path == "/repositories/7"):
            return self.answer(404)
        rest = path[len("/repos/ana/shop"):] if path != "/repositories/7" else ""
        if rest == "":
            return self.answer(200, repo)
        if rest.startswith("/tarball/"):
            return self.answer(302, None, Location="https://codeload.github.com/" + rest)
        if rest == "/commits/main":
            return self.answer(200, {"sha": "c0"})
        if rest.startswith("/git/commits/"):
            return self.answer(200, {"tree": {"sha": "t0"}})
        if rest in ("/git/trees", "/git/commits"):
            s["n"] += 1
            return self.answer(201, {"sha": f"new{s['n']}"})
        if rest.startswith("/git/refs"):
            return self.answer(200, {})
        if rest == "/pulls":
            s["branch"] = body["head"]
            return self.answer(201 if s["pulls"] else 403, {"number": 5, "html_url": "https://github.com/Ana/Shop/pull/5"})
        if rest == "/pulls/5":
            return self.answer(200, {"state": s["pull"], "html_url": "https://github.com/Ana/Shop/pull/5", "head": {"sha": "h1", "ref": s["branch"]}})
        self.answer(404)

    do_GET = do_POST = do_PATCH = handle_any


def pack(files):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as tar:
        for name, content, *kind in files:
            m = tarfile.TarInfo("Ana-Shop-c0/" + name)
            m.mode = 0o755 if name.endswith(".sh") else 0o644
            if kind:
                m.type, m.linkname = tarfile.SYMTYPE, content
                tar.addfile(m)
            else:
                m.size = len(content)
                tar.addfile(m, io.BytesIO(content))
    return out.getvalue()


class GitHub(Base):
    def setUp(self):
        super().setUp()
        self.s = FakeGitHub.state
        self.s.update(calls=[], push=True, pulls=True, pull="open", branch="", n=0)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeGitHub)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.keep = github.API, github.open_files
        github.API = f"http://127.0.0.1:{self.server.server_address[1]}"
        self.files = [("app.py", b"import os\nprint('old')\n"), ("run.sh", b"echo 1\n"), ("away", "/etc/passwd", "link"), ("../out.txt", b"x"), (".env", b"KEY=1")]
        github.open_files = lambda address: io.BytesIO(pack(self.files))
        core.sql("INSERT INTO providers(name,url,key) VALUES('openrouter','http://127.0.0.1:1/','key')")
        team.save_ai("Any", "x/any", ["text", "code"], "medium", 1, paid=False)

    def tearDown(self):
        github.API, github.open_files = self.keep
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def shop(self):
        github.connect(KEY)
        made = projects.create("Shop", "https://github.com/ana/shop.git")
        core.sql("UPDATE projects SET spec='s', version=1, prep='ok' WHERE id=?", made)
        return made

    def edited(self, text=EDIT):
        """Gather, let the AI answer with edits, and deliver them."""
        _, a, _ = spec.request("Change what app.py will print", project="Shop", kind="code", edit=True, level="simple")
        self.assertTrue(github.work())
        t = self.task(a)
        self.assertIn("print('old')", t["files"])
        core.sql("UPDATE tasks SET status='queued', stage='apply', patch=? WHERE id=?", text, a)
        self.assertTrue(github.work())
        return self.task(a)

    def test_names(self):
        for good in ("https://github.com/Ana/Shop", "https://github.com/Ana/Shop.git", "git@github.com:Ana/Shop.git", " Ana/Shop/ "):
            self.assertEqual(github.name_of(good), "Ana/Shop")
        for bad in ("https://evil.com/Ana/Shop", "https://u:p@github.com/Ana/Shop", "Ana/..", "Ana", "Ana/Shop/tree/x", "Ana/Shop?x", None):
            self.assertIsNone(github.name_of(bad))

    def test_access(self):
        self.refused("github_key", github.connect, "short")
        self.refused("github_key", github.connect, "ghp_" + "b" * 30)
        self.refused("github_connect", projects.create, "Shop", "Ana/Shop")  # private, and nobody connected
        self.assertEqual(github.repositories()["repositories"], [])
        projects.create("Open", "open/source")  # public: no key needed, read-only
        self.assertEqual(projects.find("Open")["push"], 0)
        self.assertEqual(github.connect(KEY), "ana")
        found = github.repositories()
        self.assertEqual((found["login"], found["repositories"]), ("ana", [{"name": "Ana/Shop", "private": True, "push": True}]))
        self.assertNotIn(KEY, json.dumps(found))
        self.assertIs(type(core.db.execute("SELECT token FROM github").fetchone()[0]), bytes)
        self.assertEqual(github.look("ana/old")["name"], "Ana/Shop")  # renamed
        made = projects.create("Shop", "Ana/Shop")
        self.assertEqual((projects.by_id(made)["repo"], projects.by_id(made)["push"]), ("https://github.com/Ana/Shop", 1))
        github.disconnect()
        self.assertIsNone(github.access())
        self.refused("read_only", tasks.create_task, "x", "Shop", edit=True)

    def test_only_githubs_own_file_server(self):
        for address in ("http://codeload.github.com/x", "https://evil.com/x", "https://codeload.github.com@evil.com/x", {"a": 1}):
            self.refused("github_silent", self.keep[1], address)

    def test_reads_without_a_computer(self):
        self.shop()
        a, _ = tasks.create_task("Explain the imports", "Shop")
        self.assertTrue(github.work())
        t = self.task(a)
        self.assertEqual(t["status"], "queued")
        self.assertIn("print('old')", t["files"])
        for private in ("KEY=1", "root:", "out.txt"):
            self.assertNotIn(private, t["files"])
        self.assertFalse(github.work())

    def test_delivers_a_pull_request_and_builds_on_it(self):
        self.shop()
        t = self.edited()
        self.assertEqual(t["status"], "done", t["result"])
        self.assertIn("https://github.com/Ana/Shop/pull/5", t["result"])
        sent = {path.split("/", 4)[-1]: body for method, path, body in self.s["calls"] if method == "POST"}
        self.assertEqual(sent["git/trees"]["tree"], [{"path": "app.py", "mode": "100644", "type": "blob", "content": "import os\nprint('new')\n"}])
        self.assertEqual(sent["git/commits"]["parents"], ["c0"])
        self.assertTrue(sent["git/refs"]["ref"].startswith("refs/heads/skynet/"))
        self.assertNotIn("Change what app.py will print", json.dumps(sent))  # the request is private; the repository may not be
        self.s["calls"].clear()
        self.edited()
        changes = [(m, re.sub("[0-9a-f]{8}$", "*", p)) for m, p, _ in self.s["calls"] if m != "GET"]
        self.assertEqual(changes[-1], ("PATCH", "/repos/Ana/Shop/git/refs/heads/skynet/*"))
        self.assertNotIn(("POST", "/repos/Ana/Shop/pulls"), changes)
        self.s.update(pull="closed", calls=[])
        self.edited()
        self.assertIn("/repos/Ana/Shop/pulls", [p for _, p, _ in self.s["calls"]])  # merged or closed: a new one
        self.assertFalse([p for m, p, _ in self.s["calls"] if m != "GET" and p.endswith("/main")])

    def test_key_that_cannot_open_pull_requests(self):
        self.shop()
        self.s["pulls"] = False
        self.assertIn("/compare/skynet/", self.edited()["result"])

    def test_broken_or_forbidden_edits_are_not_sent(self):
        self.shop()
        for text in (EDIT.replace("print('new')", "print('new'"), EDIT.replace("app.py", "../x.py"), EDIT.replace("app.py", ".github/workflows/x.yml"),
                     "<<<<<<< away\n=======\nx\n>>>>>>>\n"):
            tasks.cancel_task(self.edited(text)["id"])
        self.assertEqual([p for m, p, _ in self.s["calls"] if m != "GET"], [])

    def test_folder_from_github_answers_for_the_repository(self):
        self.shop()
        folder = [{"name": "my-shop", "edit": True, "share": False, "github": "Ana/Shop"}]
        workers.next_task("pc", folder, ["claude"])
        a, _ = tasks.create_task("Change what app.py will print", "Shop", ai="Claude", edit=True)
        t = workers.next_task("pc", folder, ["claude"])
        self.assertEqual((t["id"], t["project"]), (a, "my-shop"))
        self.assertNotIn("ana/shop", projects.folders())

    # ---- the AIs of a plan, with no folder of the repository on any computer

    def mac(self, *vias, folders=()):
        return workers.next_task("mac", list(folders), list(vias))

    def only_plans(self, *vias):
        team.remove_ai("Any")
        self.mac(*vias)
        github.announce()

    def test_ais_of_a_plan_get_the_repository_as_text(self):
        self.shop()
        for name, via in (("Claude", "claude"), ("ChatGPT", "codex"), ("Muse Code", "muse")):
            self.s["calls"].clear()
            self.mac(via)
            _, a, _ = spec.request("Change what it will print", project="Shop", kind="code", edit=True, level="simple", ai=name)
            self.assertIsNone(self.mac(via))  # the server reads the repository first
            self.assertTrue(github.work())
            t = self.mac(via)
            self.assertEqual((t["id"], t["via"], t["project"], t["edit"], t["edits"], t["gather"], t["web"]), (a, via, None, False, True, False, False))
            self.assertIn("print('old')", t["prompt"])
            self.assertIn("<<<<<<< path/of/file", t["prompt"])
            for private in ("KEY=1", KEY):
                self.assertNotIn(private, json.dumps(t))
            workers.report("mac", a, "done", EDIT, 10)
            self.assertEqual([m for m, _, _ in self.s["calls"] if m != "GET"], [])
            self.assertTrue(github.work())
            self.assertEqual(self.task(a)["status"], "done", self.task(a)["result"])
            self.assertIn("/pull/5", self.task(a)["result"])
            core.sql("UPDATE projects SET prep='ok'")

    def test_correction_after_a_check_still_reaches_github(self):
        self.shop()
        self.only_plans("claude")
        _, a, _ = spec.request("Change what it will print", project="Shop", kind="code", edit=True)
        github.work()
        self.mac("claude")
        workers.report("mac", a, "done", EDIT, 10)
        check = self.mac("claude")
        self.assertIn("print('new')", check["prompt"])
        self.assertFalse(check["edits"])
        workers.report("mac", a, "done", "FIX\nIt must print better", 10)
        t = self.mac("claude")
        self.assertIn("It must print better", t["prompt"])
        workers.report("mac", a, "done", EDIT.replace("new", "better"), 10)
        self.mac("claude")
        workers.report("mac", a, "done", "OK", 10)
        self.assertTrue(github.work())
        self.assertEqual((self.task(a)["status"], self.task(a)["verify"]), ("done", "fixed"))
        self.assertIn("print('better')", json.dumps(self.s["calls"]))

    def test_edits_that_do_not_fit_are_written_again_from_new_excerpts(self):
        self.shop()
        self.only_plans("claude")
        _, a, _ = spec.request("Change what it will print", project="Shop", kind="code", edit=True, level="simple")
        github.work()
        self.mac("claude")
        workers.report("mac", a, "done", EDIT.replace("print('old')", "print('other')"), 10)
        github.work()  # refuses them
        self.assertEqual((self.task(a)["status"], self.task(a)["files"]), ("queued", None))
        github.work()
        self.assertIn("not found in app.py", self.mac("claude")["prompt"])
        self.assertEqual([m for m, _, _ in self.s["calls"] if m != "GET"], [])

    def test_computer_that_goes_away_does_not_lose_the_task(self):
        self.shop()
        self.only_plans("claude")
        _, a, _ = spec.request("Change what it will print", project="Shop", kind="code", edit=True)
        github.work()
        self.mac("claude")
        core.sql("UPDATE tasks SET beat=0 WHERE id=?", a)
        tasks.housekeeping()
        self.assertEqual(self.task(a)["status"], "queued")
        core.sql("UPDATE computers SET beat=0 WHERE name='mac'")
        self.assertEqual((waiting.waiting(self.task(a))["code"], waiting.waiting(self.task(a))["computers"]), ("offline", ["mac"]))

    def test_connected_folder_comes_first(self):
        self.shop()
        folder = {"name": "my-shop", "edit": True, "share": True, "patch": True, "github": "Ana/Shop"}
        self.only_plans("claude")
        self.mac("claude", folders=[folder])
        _, a, _ = spec.request("Change what it will print", project="Shop", kind="code", edit=True)
        self.assertFalse(github.work())
        t = self.mac("claude", folders=[folder])
        self.assertEqual((t["project"], t["edit"], t["edits"]), ("my-shop", True, False))

    def test_edits_leave_the_computer_as_written(self):
        """They are compared with the real files on the server, so hiding part of a line here would break them."""
        said, keep = "api_key = load_the_key()", job.run
        job.run = lambda *a: ("done", said, 1, None)
        try:
            t = {"id": 1, "project": None, "edit": False, "prompt": "x", "level": "medium", "web": False, "via": "codex"}
            c = {"projects": {}, "codex_off": []}
            self.assertEqual(job.execute(None, c, {"codex": "codex"}, dict(t, edits=True))[1], said)
            self.assertNotEqual(job.execute(None, c, {"codex": "codex"}, t)[1], said)
        finally:
            job.run = keep

    # ---- the address written in a request

    def test_address_in_a_request_opens_the_repository(self):
        asked = "Fix the bot in https://github.com/ana/shop, please"
        self.refused("github_connect", creation.start, asked)  # private: says so, instead of creating without the code
        self.assertEqual((projects.names(), core.sql("SELECT id FROM creations")), ([], []))
        github.connect(KEY)
        self.only_plans("claude")
        c = creation.find(creation.start(asked))
        p = projects.by_id(c["project_id"])
        self.assertEqual((p["name"], p["repo"], p["push"], c["own"]), ("Shop", "https://github.com/Ana/Shop", 1, 0))
        core.sql("UPDATE projects SET prep='ok'")
        creation.advance()
        github.work()
        t = self.mac("claude")
        self.assertIn("print('old')", t["prompt"])
        self.assertIn("or folder", t["prompt"])
        self.assertEqual(creation.find(creation.start("Again: github.com/Ana/Shop."))["project_id"], p["id"])

    def test_address_given_later_to_a_project_without_repository(self):
        github.connect(KEY)
        c = creation.start("Fix my bot")
        self.assertEqual(projects.by_id(creation.find(c)["project_id"])["repo"], "")
        core.sql("UPDATE creations SET status='doubt', stage='end', analysis='a' WHERE id=?", c)
        creation.reply(c, "Use git@github.com:Ana/Shop.git")
        self.assertEqual(creation.find(c)["stage"], "analysis")  # it looks at the files now
        p = projects.by_id(creation.find(c)["project_id"])
        self.assertEqual(p["repo"], "https://github.com/Ana/Shop")
        projects.linked("Like https://github.com/open/source", p["name"])  # a project keeps the repository it has
        self.assertEqual(projects.by_id(p["id"])["repo"], "https://github.com/Ana/Shop")

    def test_what_is_not_a_repository_address(self):
        for text in ("Ana/Shop", "https://notgithub.com/Ana/Shop", "https://evil.com/github.com/Ana/Shop", "https://github.com/settings/tokens", "https://github.com/ana", None):
            self.assertIsNone(projects.linked(text))
        self.assertEqual(self.s["calls"], [])

    def test_never_creates_without_the_code(self):
        self.shop()
        for ai in team.ais():
            team.enable_ai(ai["name"], False)
        c = creation.start("Fix the bot", "Shop")
        creation.advance()
        self.assertEqual((creation.find(c)["task"], json.loads(creation.find(c)["wait"])["code"]), (None, "no_project_ai"))


class Remote(unittest.TestCase):
    def test_only_the_name_leaves_the_computer(self):
        with tempfile.TemporaryDirectory() as temp:
            subprocess.run(["git", "init", "-q", temp], check=True)
            self.assertIsNone(project.github_name(Path(temp)))
            subprocess.run(["git", "-C", temp, "remote", "add", "origin", "x"], check=True)
            for url, name in (("https://user:secret@github.com/Ana/Shop.git", "Ana/Shop"), ("git@github.com:Ana/Shop.git", "Ana/Shop"),
                              ("https://notgithub.com/Ana/Shop", None), ("https://gitlab.com/Ana/Shop", None)):
                subprocess.run(["git", "-C", temp, "remote", "set-url", "origin", url], check=True)
                self.assertEqual(project.github_name(Path(temp)), name)


if __name__ == "__main__":
    unittest.main()
