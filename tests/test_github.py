import io
import json
import re
import subprocess
import tarfile
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from common import Base
import catalog
import core
import creation
import extras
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
        repo = {"full_name": "Ana/Shop", "private": s.get("private", True), "permissions": {"push": s["push"]}, "default_branch": "main"}
        if path.startswith("/user/repos"):
            return self.answer(200, [repo])
        if path == "/repos/open/source":
            return self.answer(200, {"full_name": "open/source", "private": False, "default_branch": "main"})
        if path.startswith("/repos/open/source/"):
            return self.answer(200, {"sha": "o0"}) if "/commits/" in path else self.answer(302, None, Location="https://codeload.github.com/open")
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
        if rest == "/pulls/5/merge":
            return self.answer(200, {"merged": True}) if body["merge_method"] == s["method"] else self.answer(405)
        if rest.startswith("/actions/runs"):
            return self.answer(200, {"workflow_runs": s["runs"]})
        if rest.endswith("/status"):
            return self.answer(200, {"state": s["status"] or "pending", "total_count": int(bool(s["status"]))})
        if rest == "/pulls/5":
            return self.answer(200, {"state": s["pull"], "mergeable_state": s["ready"], "html_url": "https://github.com/Ana/Shop/pull/5", "head": {"sha": s.get("head") or "h1", "ref": s["branch"]}})
        self.answer(404)

    do_GET = do_POST = do_PATCH = do_PUT = do_DELETE = handle_any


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


PASSED = {"status": "completed", "conclusion": "success"}


class GitHub(Base):
    def setUp(self):
        super().setUp()
        self.s = FakeGitHub.state
        self.s.update(calls=[], private=True, head=None, method="merge", runs=[PASSED], status=None, ready="clean", push=True, pulls=True, pull="open", branch="", n=0)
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
        self.assertEqual(catalog.repositories()["repositories"], [])
        projects.create("Open", "open/source")  # public: no key needed, read-only
        self.assertEqual(projects.find("Open")["push"], 0)
        self.assertEqual(github.connect(KEY), "ana")
        found = catalog.repositories()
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
            self.assertEqual(self.task(a)["stage"], "review")
            core.sql("UPDATE tasks SET status='queued', stage='apply', verify='ok' WHERE id=?", a)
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
        self.mac("claude")
        workers.report("mac", a, "done", "OK", 10)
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

    # ---- the other repositories, and the way back

    def with_source(self):
        """Shop, plus open/source to read. Each address delivers its own files."""
        made = self.shop()
        extras.change(made, "https://github.com/open/source")
        github.open_files = lambda address: io.BytesIO(pack([("lib.py", b"def shared_rule():\n    return 42\n"), (".env", b"KEY=2")] if address.endswith("/open") else self.files))
        return made

    def test_other_repositories_reach_every_ai_only_to_read(self):
        made = self.with_source()
        self.assertEqual(projects.overview()[0]["more"], ["open/source"])
        for name, via in (("Any", None), ("Claude", "claude"), ("ChatGPT", "codex")):
            self.mac(*[via] if via else [])
            _, a, _ = spec.request("Use the shared rule in app.py print", project="Shop", kind="code", edit=True, level="simple", ai=name)
            self.assertEqual(waiting.waiting(self.task(a)), {"code": "repos"})
            self.assertFalse(github.work())  # nobody starts before
            self.assertTrue(extras.gather())
            self.assertFalse(extras.gather())
            github.work()
            said = tasks.full_prompt(self.task(a))
            self.assertIn("=== open/source: lib.py ===", said)
            self.assertIn("return 42", said)
            self.assertIn("print('old')", said)
            self.assertNotIn("KEY=2", said)
            tasks.cancel_task(a)
        extras.change(made, remove="open/source")
        self.assertEqual(self.task(tasks.create_task("x", "Shop")[0])["fetch"], 0)

    def test_folder_and_project_without_repository_read_them_too(self):
        self.with_source()
        workers.next_task("pc", [{"name": "site", "edit": True}], ["claude"])
        for made, name in ((projects.create("Site", "site"), "Site"), (projects.create("Idea", None), "Idea")):
            extras.change(made, "open/source")
            a, _ = tasks.create_task("Explain the shared rule", name, ai="Claude")
            extras.gather()
            t = workers.next_task("pc", [{"name": "site", "edit": True}], ["claude"])
            self.assertEqual((t["id"], t["project"]), (a, "site" if name == "Site" else None))
            self.assertIn("return 42", t["prompt"])
            workers.report("pc", a, "cancelled")

    def test_repository_that_cannot_be_read_stops_the_task(self):
        made = self.with_source()
        core.sql("UPDATE projects SET more=? WHERE id=?", json.dumps(["gone/away"]), made)
        a, _ = tasks.create_task("x", "Shop")
        extras.gather()
        self.assertEqual((self.task(a)["status"], self.task(a)["result"][:10]), ("failed", "gone/away:"))
        a, _ = tasks.create_task("x", "Shop")
        tasks.cancel_task(a)
        self.assertFalse(extras.gather())

    def test_limits_of_the_other_repositories(self):
        made = self.with_source()
        self.refused("repo_same", extras.change, made, "ana/shop")
        extras.change(made, "open/source")  # again: nothing changes
        self.assertEqual(projects.others(projects.by_id(made)), ["open/source"])
        core.sql("UPDATE projects SET more=? WHERE id=?", json.dumps(["a/" + str(n) for n in range(5)]), made)
        self.refused("repos_full", extras.change, made, "open/source")

    def test_choose_the_repository_that_saves(self):
        self.shop()
        made = projects.create("Mix", "open/source")
        extras.change(made, "ana/shop")
        extras.save_in(made, "Ana/Shop")
        p = projects.by_id(made)
        self.assertEqual((p["repo"], p["push"], projects.others(p)), ("https://github.com/Ana/Shop", 1, ["open/source"]))
        self.refused("repo_no_push", extras.save_in, made, "open/source")
        self.refused("bad_request", extras.save_in, made, "ana/other")
        idea = projects.create("Idea", None)
        extras.change(idea, "ana/shop")
        extras.save_in(idea, "Ana/Shop")
        self.assertEqual((projects.by_id(idea)["push"], projects.others(projects.by_id(idea))), (1, []))

    # ---- merged by itself

    def sent(self, **task):
        """A change that reached the pull request a while ago. Returns the project."""
        made = projects.find("Shop")["id"] if projects.find("Shop") else self.shop()
        _, a, _ = spec.request("Change what app.py will print", project="Shop", kind="code", edit=True, level="simple")
        github.work()
        values = dict(dict(status="queued", stage="apply", patch=EDIT, verify="ok"), **task)
        core.sql(f"UPDATE tasks SET {','.join(k + '=?' for k in values)} WHERE id=?", *values.values(), a)
        self.assertTrue(github.work())
        self.assertEqual(self.task(a)["status"], "done", self.task(a)["result"])
        return self.later(made)

    def later(self, made, seconds=100):
        due = json.loads(projects.by_id(made)["due"])
        self.s["head"] = f"new{self.s['n']}"
        core.sql("UPDATE projects SET due=? WHERE id=?", json.dumps([due[0], time.time() - seconds, 0, due[3]]), made)
        return made

    def merges(self):
        return [b for m, p, b in self.s["calls"] if p.endswith("/merge")]

    def last(self):
        return core.sql("SELECT text FROM history ORDER BY id DESC LIMIT 1")[0]["text"]

    def test_checked_change_is_merged(self):
        made = self.sent()
        self.assertTrue(extras.merge())
        self.assertEqual(self.merges(), [{"sha": self.s["head"], "merge_method": m} for m in ("squash", "merge")])  # this one allows no squash
        self.assertEqual(self.s["calls"][-1][0], "DELETE")
        self.assertIn("Merged into the main branch: https://github.com/Ana/Shop/pull/5", self.last())
        self.assertIsNone(projects.by_id(made)["due"])
        self.assertFalse(extras.merge())

    def test_what_nobody_checked_is_not_merged(self):
        made = self.sent(verify=None, grp=1)  # a part of a divided request
        self.assertFalse(extras.merge())
        self.sent()  # another change does not vouch for that part
        self.assertFalse(extras.merge())
        self.sent(criteria="E1")  # the last task looks at the whole
        self.assertTrue(extras.merge())
        self.assertIsNone(projects.by_id(made)["due"])

    def test_waits_before_merging(self):
        made = self.sent()
        for change in (lambda: self.later(made, 5), lambda: core.sql("UPDATE tasks SET status='queued'")):
            change()
            self.s["calls"].clear()
            self.assertFalse(extras.merge())
            self.assertEqual(self.s["calls"], [])
            self.later(made)
        core.sql("UPDATE tasks SET status='done'")
        self.s.update(ready="unstable", runs=[{"status": "in_progress", "conclusion": None}])
        self.assertFalse(extras.merge())
        self.assertIsNotNone(projects.by_id(made)["due"])
        self.s["calls"].clear()
        self.assertFalse(extras.merge())  # does not ask again at once
        self.assertEqual(self.s["calls"], [])

    def test_tests_that_start_late(self):
        """GitHub calls a pull request clean while no test has started."""
        going = {"status": "queued", "conclusion": None}
        for runs, status, seconds, merged in (([], None, 100, False), ([], None, 700, True), ([going], None, 700, False), ([PASSED, going], None, 700, False),
                                              ([], "pending", 700, False), ([], "success", 100, True),
                                              ([{"status": "completed", "conclusion": "action_required"}], None, 700, False)):
            with self.subTest(runs=runs, status=status, seconds=seconds):
                made = self.later(self.sent(), seconds)
                self.s.update(runs=runs, status=status)
                self.assertEqual(extras.merge(), merged)
                self.assertEqual(projects.by_id(made)["due"] is None, merged)  # not merged: it asks again later

    def test_does_not_merge_and_says_why(self):
        for ready, runs, seconds, why in (("dirty", [], 100, "conflicts"), ("blocked", [], 4000, "asks for a review"),
                                          ("unstable", [{"status": "completed", "conclusion": "failure"}], 100, "tests did not pass")):
            made = self.later(self.sent(), seconds)
            self.s.update(ready=ready, runs=runs)
            self.assertFalse(extras.merge())
            self.assertEqual(self.merges(), [])
            self.assertIn("Not merged.", self.last())
            self.assertIn(why, self.last())
            self.assertIsNone(projects.by_id(made)["due"])

    def test_what_the_owner_changed_is_left_alone(self):
        for change in ({"head": "theirs"}, {"pull": "closed"}):
            made = self.sent()
            self.s.update(change)
            self.assertFalse(extras.merge())
            self.assertEqual((self.merges(), projects.by_id(made)["due"]), ([], None))
            self.s["pull"] = "open"

    def test_simple_change_is_checked_before_github(self):
        self.shop()
        self.only_plans("claude")
        _, a, _ = spec.request("Change what it will print", project="Shop", kind="code", edit=True, level="simple")
        github.work()
        self.mac("claude")
        workers.report("mac", a, "done", EDIT, 10)
        self.assertFalse(github.work())
        self.assertEqual(self.task(a)["stage"], "review")

    def creation(self, made, **more):
        values = dict(project_id=made, title="Plan A", type="document", status="done", result="# Plan", finished=time.time(), **more)
        return core.insert(f"INSERT INTO creations({','.join(values)}) VALUES({','.join('?' * len(values))})", *values.values())

    def test_results_go_back_to_the_repository(self):
        made = self.shop()
        c = self.creation(made)
        self.assertTrue(extras.keep())
        sent = [b for m, p, b in self.s["calls"] if p.endswith("/git/trees")]
        self.assertEqual((sent[0]["tree"][0]["path"], sent[0]["tree"][0]["content"]), (f"docs/skynet/{c}-plan-a.md", "# Plan"))
        self.assertFalse(extras.keep())
        core.sql("UPDATE creations SET finished=finished+1")  # changed later: the same file, in the same pull request
        self.s["calls"].clear()
        self.assertTrue(extras.keep())
        self.assertIn("PATCH", [m for m, _, _ in self.s["calls"]])
        self.assertIn("/pull/5", core.sql("SELECT text FROM history ORDER BY id DESC LIMIT 1")[0]["text"])

    def test_results_are_never_published_nor_sent_late(self):
        made = self.shop()
        self.s["private"] = False
        self.creation(made)
        extras.keep()
        self.s["private"] = True
        old = self.creation(made)
        core.sql("UPDATE creations SET finished=1 WHERE id=?", old)
        self.assertFalse(extras.keep())
        self.assertEqual([m for m, _, _ in self.s["calls"] if m != "GET"], [])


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
