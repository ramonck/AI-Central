"""Several people on one server: who may come in, and that nobody reaches what belongs to another, by any address."""
import contextlib
import json
import os
import re
import sqlite3
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

from common import ROOT
import attachments
import central
import core
import github
import moving
import networks
import pairing
import people
import projects
import push
import window
import schedules
import sharing
import spec
import tasks
import workers
from test_http import Server

MARK = "ANAS-PRIVATE"
OTHER = "BRUNOS-OWN"
PASSWORD = "a long password"
WINDOWS = {k: v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "TEMP", "TMP")}  # Python does not start there without them


class People(Server):
    def sign(self, name, password=PASSWORD, path="/api/login", **more):
        status, body, cookie = self.call(self.web, "POST", path, {"name": name, "password": password, **more}, **self.page())
        return status, json.loads(body), cookie and cookie.split(";")[0]

    def ask(self, cookie, path, body=None):
        extra = {} if body is None else self.page()
        status, data, _ = self.call(self.web, "GET" if body is None else "POST", path, body, Cookie=cookie, **extra)
        return status, json.loads(data) if data[:1] in b"{[" else data

    def newcomer(self, ana, name):
        code = self.ask(ana, "/api/invite", {})[1]["code"]
        status, _, cookie = self.sign(name, path="/api/join", code=code)
        self.assertEqual(status, 200)
        return cookie



class Accounts(People):
    def test_first_person_chooses_a_name(self):
        self.assertTrue(self.ask("", "/api/hello")[1]["first"])
        self.assertEqual(self.sign("Mallory", "a wrong password")[0], 401)
        self.assertEqual(self.sign("Ana")[0], 200)
        self.assertFalse(self.ask("", "/api/hello")[1]["first"])
        self.assertEqual(self.sign("Mallory")[0], 401)  # the right password, but the name is settled
        self.assertEqual(self.sign(" ANA ")[0], 200)

    def test_only_with_an_invitation_and_only_once(self):
        ana = self.sign("Ana")[2]
        self.assertEqual(self.sign("Bruno", path="/api/join", code="guess")[1]["code"], "bad_invite")
        code = self.ask(ana, "/api/invite", {})[1]["code"]
        self.assertEqual(self.sign("ana", path="/api/join", code=code)[1]["code"], "person_taken")
        self.assertEqual(self.sign("Bruno", "short", path="/api/join", code=code)[1]["code"], "weak_password")
        status, _, bruno = self.sign("Bruno", path="/api/join", code=code)
        self.assertEqual(status, 200)
        self.assertEqual(self.sign("Carla", path="/api/join", code=code)[1]["code"], "bad_invite")
        self.assertEqual(self.ask(bruno, "/api/invite", {})[1]["code"], "not_allowed")
        me = self.ask(bruno, "/api/state")[1]["me"]
        self.assertEqual(me["name"], "Bruno")
        self.assertNotIn("people", me)
        code = self.ask(ana, "/api/invite", {})[1]["code"]
        people.rows("UPDATE invites SET created=created-?", people.INVITE_SECONDS + 1)
        self.assertEqual(self.sign("Carla", path="/api/join", code=code)[1]["code"], "bad_invite")

    def test_sessions(self):
        ana, again = self.sign("Ana")[2], self.sign("Ana")[2]
        bruno = self.newcomer(ana, "Bruno")
        self.ask(ana, "/api/logout", {})
        self.assertEqual([self.ask(c, "/api/state")[0] for c in (ana, again, bruno)], [401, 200, 200])
        self.assertEqual(self.ask(bruno, "/api/me/password", {"old": "x", "password": "another password"})[1]["code"], "wrong_password")
        self.assertEqual(self.ask(bruno, "/api/me/password", {"old": PASSWORD, "password": "another password"})[0], 200)
        self.assertEqual([self.ask(c, "/api/state")[0] for c in (again, bruno)], [200, 401])
        self.assertEqual([self.sign("Bruno")[0], self.sign("Bruno", "another password")[0]], [401, 200])
        # by default the browser forgets; staying signed in is a choice
        self.assertNotIn("Max-Age", self.call(self.web, "POST", "/api/login", {"name": "Ana", "password": PASSWORD}, **self.page())[2])
        self.assertIn("Max-Age", self.call(self.web, "POST", "/api/login", {"name": "Ana", "password": PASSWORD, "keep": True}, **self.page())[2])

    def test_guessing_one_name_does_not_lock_the_others(self):
        ana = self.sign("Ana")[2]
        self.newcomer(ana, "Bruno")
        self.assertEqual([self.sign("Bruno", "x")[0] for _ in range(9)], [401] * 8 + [429])
        self.assertEqual(self.sign("Bruno")[0], 429)
        self.assertEqual(self.sign("Ana")[0], 200)

    def test_language_follows_the_person(self):
        ana = self.sign("Ana")[2]
        bruno = self.newcomer(ana, "Bruno")
        self.assertEqual(self.ask(ana, "/api/me/prefer", {"lang": "pt"})[0], 200)
        self.assertEqual(self.ask(ana, "/api/me/prefer", {"lang": "xx"})[0], 400)
        self.assertEqual(self.ask(self.sign("Ana")[2], "/api/state")[1]["me"]["lang"], "pt")
        self.assertIsNone(self.ask(bruno, "/api/state")[1]["me"]["lang"])

    def test_removing_an_account(self):
        ana = self.sign("Ana")[2]
        bruno, carla = self.newcomer(ana, "Bruno"), self.newcomer(ana, "Carla")
        ids = {p["name"]: p["id"] for p in self.ask(ana, "/api/state")[1]["me"]["people"]}
        token = self.ask(bruno, "/api/computer", {"name": "laptop"})[1]["token"]
        with core.acting(ids["Bruno"]):
            (core.home() / "x").write_text("x")
            home = core.home()
        self.assertEqual(self.ask(carla, "/api/person/remove", {"id": ids["Bruno"], "password": PASSWORD})[1]["code"], "not_allowed")
        self.assertEqual(self.ask(ana, "/api/person/remove", {"id": ids["Bruno"], "password": "x"})[1]["code"], "wrong_password")
        self.assertEqual(self.ask(ana, "/api/me/remove", {"password": PASSWORD})[1]["code"], "first_person")
        self.assertEqual(self.ask(ana, "/api/person/remove", {"id": ids["Bruno"], "password": PASSWORD})[0], 200)
        self.assertEqual(self.ask(carla, "/api/me/remove", {"password": PASSWORD})[0], 200)
        self.assertEqual([self.ask(c, "/api/state")[0] for c in (ana, bruno, carla)], [200, 401, 401])
        self.assertEqual(self.call(self.web, "POST", "/worker/next", {}, Authorization="Bearer " + token)[0], 401)
        self.assertFalse(home.exists() or list((core.DB_PATH.parent / "people").glob("*")))
        with core.acting(ids["Bruno"]):  # work that was still running stops, and leaves nothing behind
            for late in (core.home, people.me, lambda: core.sql("SELECT 1")):
                self.assertRaises(core.Gone, late)
        home.mkdir(parents=True)
        people.start()
        self.assertFalse(home.exists())
        self.newcomer(ana, "Bruno")
        self.assertNotIn(people.by_name("Bruno")["id"], ids.values())  # never inherits an old number


class Apart(People):
    """Ana has one of everything. Bruno then tries every address, with her ids and names."""

    def setUp(self):
        super().setUp()
        found = lambda address: {"name": github.name_of(address), "private": True, "push": True}
        for module, name, value in ((github, "API", "http://127.0.0.1:1"), (github, "look", found), (push, "fetch", lambda *a, **k: None)):
            p = mock.patch.object(module, name, value)
            p.start()
            self.addCleanup(p.stop)

    def fill(self, who, mark):
        with core.acting(who):
            workers.next_task(f"{mark} pc", [{"name": f"{mark} site", "edit": True, "share": True}], ["claude"])
            core.sql("INSERT INTO providers VALUES('openrouter','http://127.0.0.1:1/',?)", mark + "-KEY")
            core.sql("INSERT INTO ais(name,via,model,kinds,priority,enabled,level,provider,paid) VALUES(?,'api','m','text',1,1,'medium','openrouter',1)", mark + " AI")
            p = projects.create(mark + " project", "https://github.com/owner/" + mark, mark)
            core.sql("INSERT INTO github(login,token) VALUES(?,?)", mark, mark + "-KEY")
            spec.accept(p, mark + " spec")
            t, _ = tasks.create_task(mark + " chat")
            t, _ = tasks.create_task(mark + " task", mark + " project")
            core.sql("UPDATE tasks SET status='done', finished=?, result=? WHERE id=?", time.time(), mark + " result", t)
            schedules.create_schedule(mark + " schedule", "daily", "08:00")
            core.sql("INSERT INTO spending VALUES('2026-12',4)")
            moving.save_about(mark + " about")
            moving.bring(p, "Claude", [{"text": mark + " old chat", "at": 1}])
            push.add("https://web.push.apple.com/" + mark)
            account = networks.save_account("youtube", mark, mark, {"client": "c", "secret": mark, "refresh": "r"})
            c = core.insert("INSERT INTO channels(name,idea,format,language,accounts,characters,enabled,frequency,hour,next) "
                            "VALUES(?,?,'drawing','en','[]','[]',0,'daily','08:00',1)", mark, mark)
            e = core.insert("INSERT INTO episodes(channel,number,trial,due,stage,links,created,file) VALUES(?,1,0,1,'done','{}',1,'post.jpg')", c)
            import posts
            (posts.folder(c, e) / "post.jpg").write_bytes(mark.encode())
            made = core.insert("INSERT INTO creations(project_id,title,request,type,stage,status,analysis,prototype,spec,evals,tests,result,runs,created,updated) "
                               "VALUES(?,?,?,'app','check','running',?,?,?,'[]',?,?,1,1,1)", p, *[mark + " result"] * 7)
            from io import BytesIO
            data = mark.encode() * 9
            file = attachments.receive(BytesIO(data), len(data), mark + ".txt")["id"]
            attachments.link([file], "task", t)
            return {"file": file, "creation": made, "task": t, "project": p, "channel": c, "account": account, "episode": e}

    def everything(self, who):
        with core.acting(who):
            names = [r["name"] for r in core.sql("SELECT name FROM sqlite_master WHERE type='table'")]
            files = {str(f): f.read_bytes() for f in core.home().rglob("*") if f.is_file()}
            return {n: [tuple(dict(r).values()) for r in core.sql(f"SELECT * FROM {n}")] for n in names}, files

    def bodies(self, a, mark):
        """What Bruno sends to each address. A new endpoint must be added here."""
        name, t, p = f"{mark} project", a["task"], a["project"]
        return {
            "/api/task": [{"prompt": "x", "project": name}, {"prompt": "x", "parent": t}, {"prompt": "x", "attached": [a["file"]]}, {"prompt": "x", "ai": mark + " AI"},
                          {"prompt": "x", "project": mark + " site"}, {"prompt": "x", "computer": mark + " pc", "project": name}],
            "/api/plan": [{"prompt": "x", "project": name}, {"prompt": "x", "ai": mark + " AI"}],
            "/api/cancel": [{"id": t}],
            "/api/ai": [{"name": mark + " AI", "model": "x", "kinds": ["text"], "level": "medium", "priority": 1, "provider": "openrouter", "paid": True}],
            "/api/provider": [{"name": "openrouter"}],
            "/api/provider/remove": [{"name": "openrouter"}],
            "/api/ai/enable": [{"name": mark + " AI", "enabled": False}, {"name": "Claude", "enabled": False}],
            "/api/ai/model": [{"name": "Claude", "model": "opus"}],
            "/api/ai/remove": [{"name": mark + " AI"}],
            "/api/creation": [{"prompt": "x", "attached": [a["file"]]}, {"prompt": "x", "project": name}, {"prompt": "x"}],
            "/api/creation/repo": [{"id": a["creation"], "use": "z/z"}, {"id": a["creation"], "new": "z"}, {"id": a["creation"]}],
            "/api/index": [{"on": False}, {"on": True}, {"on": True, "name": "z/skynet-index"}],
            "/api/creation/reply": [{"id": a["creation"], "text": "z"}],
            "/api/creation/cancel": [{"id": a["creation"]}],
            "/api/creation/ran": [{"id": a["creation"], "run": 1, "report": {"passed": ["E1"], "failed": [], "errors": [], "findings": []}}],
            "/api/project": [{"name": "y", "repo": "https://github.com/z/y"}],
            "/api/project/save": [{"id": p, "repo": "https://github.com/z/z", "context": "z"}],
            "/api/project/rename": [{"id": p, "name": "z"}],
            "/api/project/repos": [{"id": p, "add": "https://github.com/z/z"}, {"id": p, "remove": "z/z"}],
            "/api/project/save-in": [{"id": p, "name": "z/z"}],
            "/api/project/prepare": [{"id": p, "what": w} for w in ("again", "skip", "undo")],
            "/api/project/delete": [{"id": p}],
            "/api/github": [{"token": "github_pat_" + "x" * 30}],
            "/api/github/forget": [{}],
            "/api/spec": [{"id": p, "text": "z"}, {"id": p, "text": "z", "task": t}],
            "/api/spec/answer": [{"id": p, "task": t, "text": "z"}],
            "/api/spec/discard": [{"id": p}],
            "/api/file/remove": [{"id": a["file"]}],
            "/api/chat/new": [{}],
            "/api/schedule": [{"id": 1, "action": "delete"}, {"id": 1, "action": "pause"}],
            "/api/channel": [{"id": a["channel"], "name": "z", "idea": "z", "format": "drawing", "language": "en", "serial": False, "scenes": 3, "kids": False,
                              "frequency": "daily", "hour": "08:00", "accounts": [a["account"]]}],
            "/api/channel/action": [{"id": a["channel"], "action": x} for x in ("resume", "trial", "delete")],
            "/api/studio": [{"image_provider": "openrouter", "image_model": "x", "image_price": 0}],
            "/api/account/start": [{"network": "youtube", "client": "client-id", "secret": "client-secret"}],
            "/api/account/finish": [{"address": networks.BACK + "?code=1&state=" + a["state"]}],
            "/api/account/instagram": [{"token": "x" * 30}],
            "/api/account/remove": [{"id": a["account"]}],
            "/api/media": [{"address": "https://127.0.0.1:1"}],
            "/api/about": [{"text": "z"}],
            "/api/bring": [{"id": p, "source": "Claude", "chats": [{"text": "z", "at": 1}]}],
            "/api/push/add": [{"address": "https://web.push.apple.com/z"}],
            "/api/push/remove": [{"address": "https://web.push.apple.com/" + mark}],
            "/api/push/test": [{}],
            "/api/share": [{"id": p, "name": "Bruno", "role": "ask"}, {"id": p, "name": "Ana", "role": "ask"}],
            "/api/share/remove": [{"id": p, "person": 1}],
            "/api/shared/ask": [{"id": i, "prompt": "x"} for i in range(1, 5)],
            "/api/shared/leave": [{"id": i} for i in range(1, 5)],
            "/api/invite": [{}],
            "/api/invite/cancel": [{"id": 1}],
            "/api/person/remove": [{"id": a["who"], "password": PASSWORD}],
            "/api/computer": [{"name": mark + " pc"}],
            "/api/computer/remove": [{"name": mark + " pc"}],
            "/api/cap": [{"cap": 1}],
            "/api/balance": [{"on": False}],
            "/api/me/prefer": [{"lang": "es"}],
            "/api/me/password": [{"old": "x", "password": "z" * 12}],
            "/api/me/remove": [{"password": "x"}],
            "/api/window": [{"what": "ais"}],
            "/api/pair": [{"code": "BCDFGHJK"}],
            "/api/pair/see": [{"code": "BCDFGHJK"}],
            "/api/logout": [{}],
        }

    def gets(self, a):
        n = {"talk": "task", "task": "task", "project": "project", "take": "project", "post": "episode", "creation": "creation", "file": "file"}
        ids = lambda kind: {a[n[kind]]} if kind in n else set(range(1, 40))
        return ["/api/state", "/api/providers", "/api/hello", "/api/github", "/api/about", "/api/news"] + [f"/api/{k}/{i}" for k in ("talk", "task", "project", "history", "post", "creation", "take", "file") for i in ids(k) | set(range(1, 9))] + \
            [f"/made/{i}/{x}" for i in {a["creation"]} | set(range(1, 9)) for x in ("page", "prototype", "run", "video")] + \
            [f"/api/shared/{i}{end}" for i in range(1, 5) for end in ("", "/1", "?before=99")]

    def attack(self, cookie, a, mark):
        before, account = self.everything(a["who"]), tuple(people.find(a["who"]))
        tokens = [tuple(t) for t in people.rows("SELECT * FROM tokens WHERE person=?", a["who"])]
        for path in self.gets(a):
            self.assertNotIn(mark, str(self.ask(cookie, path)[1]), path)
        for path, bodies in self.bodies(a, mark).items():
            if path == "/api/logout":
                continue
            for body in bodies:
                status, reply = self.ask(cookie, path, body)
                self.assertIn(status, (200, 400), path)
                said = str(reply)
                for sent in map(str, body.values()):  # repeating what Bruno typed tells him nothing
                    said = said.replace(sent, "")
                self.assertNotIn(mark, said, path)
        for path in self.gets(a):  # and again, after all he created
            said = str(self.ask(cookie, path)[1])
            self.assertFalse(re.search(re.escape(mark) + r"(-KEY| spec| result| chat| task| schedule| about| old chat)", said), path)
        self.assertEqual(self.everything(a["who"]), before)
        self.assertEqual((tuple(people.find(a["who"])), [tuple(t) for t in people.rows("SELECT * FROM tokens WHERE person=?", a["who"])]), (account, tokens))

    def test_every_address(self):
        source = (ROOT / "server" / "routes.py").read_text("utf-8")
        ana = self.sign("Ana")[2]
        bruno = self.newcomer(ana, "Bruno")
        b_id = people.by_name("Bruno")["id"]
        a = {**self.fill(1, MARK), "who": 1}
        b = {**self.fill(b_id, OTHER), "who": b_id}
        for x in (a, b):
            with core.acting(x["who"]):
                x["state"] = re.search(r"state=([\w-]+)", networks.start("youtube", "client-id", "client-secret"))[1]
        known = set(self.bodies(a, MARK)) | {"/api/open", "/api/login", "/api/join", "/api/hello", "/api/state", "/api/providers", "/api/news", "/api/file"}
        exact = (set(re.findall(r'"(/api/[a-z/]+)"', source)) | set(people.ACTIONS) | set(sharing.ACTIONS) | set(moving.ACTIONS) | set(push.ACTIONS) | set(window.ACTIONS) | set(pairing.ACTIONS)) - {"/api/shared/"}
        self.assertEqual(exact - known, set(), "add the new endpoint to Apart.bodies")
        patterns = {x for m in re.findall(r'fullmatch\(r"/api/\(?([a-z|]+)', source) for x in m.split("|")}
        self.assertEqual(patterns, {"talk", "task", "project", "history", "post", "creation", "take", "file"}, "add the new address to Apart.gets")
        for path in known - {"/api/login", "/api/join", "/api/hello"}:  # nothing without signing in
            self.assertEqual((self.ask("", path)[0], self.ask("", path, {})[0]), (401, 401), path)
        # each keeps an own session, because an attack may not end the other's
        self.attack(bruno, a, MARK)
        self.assertEqual(self.ask(ana, "/api/state")[0], 200)
        with core.acting(1):
            self.assertIn(a["state"], networks.pending)

    def test_the_first_person_sees_nothing_either(self):
        ana = self.sign("Ana")[2]
        self.newcomer(ana, "Bruno")
        who = people.by_name("Bruno")["id"]
        b = {**self.fill(who, OTHER), "who": who}
        with core.acting(who):
            b["state"] = re.search(r"state=([\w-]+)", networks.start("youtube", "client-id", "client-secret"))[1]
        with mock.patch.object(people, "erase"):  # removing an account is the one thing she may do
            self.attack(ana, b, OTHER)

    def test_computers_and_assistants_serve_one_person(self):
        ana = self.sign("Ana")[2]
        bruno = self.newcomer(ana, "Bruno")
        a = self.fill(1, MARK)
        with core.acting(1):
            t, _ = tasks.create_task(MARK + " secret work", MARK + " site")
        token = self.ask(bruno, "/api/computer", {"name": MARK + " pc"})[1]["token"]
        connector = self.ask(bruno, "/api/computer", {"name": "muse", "type": "connector"})[1]["token"]
        work = lambda path, body: json.loads(self.call(self.web, "POST", path, body, Authorization="Bearer " + token)[1])
        # the same computer name and the same folder name still give him nothing
        self.assertIsNone(work("/worker/next", {"projects": [{"name": MARK + " site", "edit": True, "share": True, "repo": "owner/" + MARK}], "vias": ["claude", "codex"]})["task"])
        self.assertNotIn(MARK, str(work("/worker/next", {"projects": [], "vias": [], "browser": True})))
        before = self.everything(1)
        for i in range(1, t + 1):
            work("/worker/ran", {"id": i, "run": 1, "report": {"passed": ["E1"], "failed": [], "errors": [], "findings": []}})
            self.assertTrue(work("/worker/beat", {"id": i, "action": "x"})["cancel"])
            work("/worker/report", {"id": i, "status": "done", "result": "forged"})
            self.assertNotIn(MARK, str(work("/worker/locate", {"id": i, "map": "x"})))
            self.assertIsNone(work("/worker/picture", {"id": i, "n": 0})["picture"])
        for name, args in (("view", {"what": "tasks"}), ("view", {"what": "ais"}), ("view", {"what": "schedules"}), ("get_result", {"id": a["task"]}),
                           ("change", {"action": "delete", "id": 1}), ("change", {"action": "disable", "name": "Claude"}), ("create_task", {"prompt": "x", "project": MARK + " project"})):
            body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}}
            said = self.call(self.connector, "POST", "/mcp", body, Authorization="Bearer " + connector)[1].decode()
            self.assertNotIn(MARK, said.replace(MARK + " site", "").replace(MARK + " pc", ""), name)  # those two are now names of his own
        self.assertEqual(self.everything(1), before)

    def test_without_a_person_every_query_fails(self):
        found = []

        def lost():
            try:
                found.append(core.sql("SELECT * FROM tasks"))
            except core.Gone as e:
                found.append(e)
        thread = threading.Thread(target=lost)
        thread.start()
        thread.join()
        self.assertIsInstance(found[0], core.Gone)

    def test_each_person_has_an_engine(self):
        ana = self.sign("Ana")[2]
        self.newcomer(ana, "Bruno")
        seen = set()

        def loop():
            seen.add(core.person())
        self.supervised((loop,), lambda: len(seen) == 2)
        self.assertEqual(seen, set(people.everyone()))

    def supervised(self, loops, done):
        """Runs the engine with these loops until done() or 10 seconds."""
        stop = threading.Event()
        with mock.patch.object(central, "LOOPS", loops):
            engine = threading.Thread(target=central.supervise, args=(stop,))
            engine.start()
            for _ in range(200):
                if done():
                    break
                time.sleep(0.05)
            stop.set()
            engine.join()

    def test_long_work_holds_nobody_and_idle_people_cost_no_threads(self):
        ana = self.sign("Ana")[2]
        for name in ("Bruno", "Carla", "Davi", "Elisa"):
            self.newcomer(ana, name)
        free, passed, twice, threads = threading.Event(), [], [], set()

        def video():
            twice.append(core.person())
            free.wait(20)

        def light():
            passed.append(core.person())
            threads.add(threading.get_ident())
        self.supervised((light,), lambda: len(passed) >= 5)
        self.assertLessEqual(len(threads), central.READY)
        passed.clear()
        self.supervised((video, light), lambda: len(set(passed)) == 5 and len(twice) == 5)
        self.assertEqual((sorted(set(passed)), sorted(twice)), (people.everyone(), people.everyone()))  # a pass still going never starts again
        free.set()

    def test_sign_in_survives_a_restart(self):
        ana = self.sign("Ana")[2]
        people.start()
        self.assertEqual(self.ask(ana, "/api/state")[0], 200)
        self.assertNotIn(ana.partition("=")[2], str([tuple(r) for r in people.rows("SELECT * FROM sessions")]))


class Upgrade(unittest.TestCase):
    def run_in(self, folder, code):
        env = {"SKYNET_DB": str(Path(folder) / "central.db"), "SKYNET_KEY": str(Path(folder) / "k"), "PATH": "", **WINDOWS}
        p = subprocess.run([sys.executable, "-c", f"import sys; sys.path.insert(0, {str(ROOT / 'server')!r})\n{code}"], env=env, capture_output=True, text=True)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def test_an_install_from_before_accounts(self):
        """The data, the password and the tokens stay, and belong to the first person."""
        with tempfile.TemporaryDirectory() as folder:
            self.run_in(folder, """
import core
core.open_db()
core.sql("INSERT INTO settings VALUES('password',?)", "00:" + core.hash_password("the old password", "00"))
core.sql("INSERT INTO tokens VALUES('pc','computer',?)", core.digest("old-token"))
core.sql("INSERT INTO projects(name,repo,context) VALUES('Old','https://example.com/x','old context')")
(core.DB_PATH.parent / "channels" / "1").mkdir(parents=True)
""")
            out = self.run_in(folder, """
import core, people
for _ in range(2):
    people.start()
    core._thread.person = 1
    assert people.token_owner("old-token", "computer") == (1, "pc")
    assert core.one("SELECT context FROM projects")["context"] == "old context"
    assert core.setting("password") is None and not core.sql("SELECT * FROM tokens")
    assert (core.home() / "channels" / "1").exists()
assert people.sign_in("Ramon", "wrong wrong wrong") is None
assert people.sign_in("Ramon", "the old password")["id"] == 1
assert people.sign_in("Other", "the old password") is None
print("good")
""")
            self.assertEqual(out, "good\n")

    def test_commands(self):
        with tempfile.TemporaryDirectory() as folder:
            def skynet(*args, text=""):
                env = {"SKYNET_DB": str(Path(folder) / "central.db"), "SKYNET_KEY": str(Path(folder) / "k"), "PATH": "", **WINDOWS}
                p = subprocess.run([sys.executable, str(ROOT / "server" / "central.py"), *args], env=env, input=text, capture_output=True, text=True)
                return p.returncode, p.stdout + p.stderr
            self.assertEqual(skynet("password", text="short\n")[0], 1)
            self.assertEqual(skynet("password", text="a long password\n")[0], 0)
            self.assertIn("1. (chooses", skynet("people")[1])
            self.assertEqual(skynet("cap", "7.5")[0], 0)
            self.assertIn("Token for pc", skynet("token", "computer", "pc")[1])
            self.assertEqual(skynet("as", "Nobody", "cap", "1")[0], 1)
            self.run_in(folder, "import core, people; people.start(); core._thread.person = 1; people.sign_in('Ana', 'a long password'); c = people.invite(); people.join(c, 'Bruno', 'b' * 12)")
            self.assertIn("2. Bruno", skynet("people")[1])
            self.assertEqual(skynet("as", "bruno", "password", text="another password\n")[0], 0)
            self.assertEqual(skynet("as", "bruno", "provider", "mine", "http://127.0.0.1:1/v1", text="\n")[0], 0)

            def count(f):
                with contextlib.closing(sqlite3.connect(Path(folder) / f)) as db:  # left open, Windows could not delete the folder
                    return db.execute("SELECT COUNT(*) FROM providers").fetchone()[0]
            self.assertEqual((count("central.db"), count("people/2.db")), (0, 1))
            self.assertEqual(skynet("as", "Bruno", "decrypt", str(Path(folder) / "copy.db"))[0], 0)
            self.assertEqual(skynet("revoke", "pc")[0], 0)


if __name__ == "__main__":
    unittest.main()
