"""The index of repositories, and the choice of where a creation is kept."""
import base64
import json
import unittest
from unittest import mock

from common import Base
import api
import catalog
import core
import created
import creation
import github
import places
import projects
import shelf
import team

README = "# Shop\n\n[![ci](https://x/y.svg)](https://x)\n\nSells **specialty coffee** with [monthly](https://x) subscriptions.\n\nToken: ghp_" + "a" * 30
ANSWER = "USE: {use}\nALSO: {also}\nNEW: {new}\nWHY: Porque sim."


def repo(name, description=None, changed="2026-01-01", push=True, **more):
    return {"full_name": name, "private": True, "permissions": {"push": push}, "description": description, "topics": [], "language": "Python", "pushed_at": changed, **more}


class Places(Base):
    def setUp(self):
        super().setUp()
        core.sql("INSERT INTO providers(name,url,key) VALUES('demo','http://127.0.0.1:1/','k')")
        for name in ("Claude", "ChatGPT"):
            team.enable_ai(name, False)
        team.save_ai("Solo", "x", ["text", "code"], "hard", 1, "demo", False)
        core.sql("INSERT INTO github VALUES('ana','key')")
        self.repos = [repo("ana/plain"), repo("ana/shop", "Online store", "2026-03-01"), repo("ana/trading-bot", "Buys and sells crypto", "2026-02-01"),
                      repo("team/docs", "Company manual", push=False), repo("ana/attic", archived=True)]
        self.calls, self.readme, self.can_create, self.empty, self.files = [], README, True, False, {}
        p = mock.patch.object(github, "call", self.call)
        p.start()
        self.addCleanup(p.stop)

    def call(self, token, path, body=None, method=None):
        self.calls.append((method or ("POST" if body else "GET"), path, body))
        unseen = core.Refused("github_unseen", "no")
        if path.startswith("/user/repos?"):
            page = int(path.rsplit("=", 1)[1])
            return self.repos[(page - 1) * 100:page * 100]
        if path == "/user/repos":
            if not self.can_create:
                raise unseen
            self.repos.append(repo("ana/" + body["name"], body["description"], "2026-04-01"))
            return self.repos[-1]
        if path.endswith("/readme"):
            if self.readme is None:
                raise unseen
            if isinstance(self.readme, core.Refused):
                raise self.readme
            return {"content": base64.b64encode(self.readme.encode()).decode()}
        if "/branches" in path:
            return [] if self.empty else [{"name": "main"}]
        if "/contents/" in path:
            if method == "PUT":
                self.files[path.rsplit("/", 1)[1]] = base64.b64decode(body["content"]).decode()
                return {}
            name = path.rsplit("/", 1)[1]
            if name not in self.files:
                raise unseen
            return {"sha": "1", "content": base64.b64encode(self.files[name].encode()).decode()}
        found = next((r for r in self.repos if path.lower() == "/repos/" + r["full_name"].lower()), None)
        if not found:
            raise unseen
        return found

    def index(self):
        while places.work():
            pass

    def ask(self, request, answer=None, project=None):
        """Start a creation and take it to the owner's choice."""
        self.prompts = []

        def reply(name, prompt, level="medium", system=""):
            self.prompts.append(prompt)
            return answer, 0.01, 100, False
        c = creation.start(request, project)
        self.index()
        with mock.patch.object(api, "ask_api", reply):
            for _ in range(4 if answer is not None else 0):
                creation.advance()
                api.work_api()
            creation.advance()
        return c

    def choice(self, c):
        return json.loads(created.find(c)["choice"])

    def test_index_without_any_ai(self):
        self.index()
        rows = {r["name"]: r for r in core.sql("SELECT * FROM catalog")}
        self.assertEqual(set(rows), {"ana/plain", "ana/shop", "ana/trading-bot", "team/docs"})  # not the archived one
        self.assertEqual(rows["ana/shop"]["about"], "Online store")
        self.assertTrue(rows["ana/shop"]["gist"].startswith("Sells specialty coffee with monthly"))
        self.assertIn("plain: Sells specialty coffee", catalog.lines("x"))  # no description: the README says it
        self.assertNotIn("ghp_", str([tuple(r.values()) for r in rows.values()]))
        self.assertIs(type(core.db.execute("SELECT about FROM catalog WHERE name='ana/shop'").fetchone()[0]), bytes)  # encrypted
        self.assertEqual(core.one("SELECT COUNT(*) n FROM tasks")["n"], 0)
        before = len(self.calls)
        self.index()
        self.assertEqual(len(self.calls), before)  # still fresh: GitHub is not asked again
        core.sql("DELETE FROM settings WHERE key='catalog'")
        self.repos = [repo("ana/shop", "Online store", "2026-05-01"), repo("ana/trading-bot", "Buys and sells crypto", "2026-02-01")]
        self.index()
        self.assertEqual([c[1] for c in self.calls[before:]], ["/user/repos?sort=pushed&per_page=100&page=1", "/repos/ana/shop/readme"])  # only what changed
        self.assertIsNone(catalog.find("team/docs"))

    def test_limit_of_github_is_respected(self):
        self.readme = core.Refused("github_limit", "limit")
        self.index()
        before = len(self.calls)
        self.index()
        self.assertEqual(len(self.calls), before)

    def test_short_however_many_repositories(self):
        self.repos = [repo(f"ana/project-{i}", "A long description of what it does " * 9) for i in range(450)] + [repo("ana/coffee", "Coffee store")]
        self.readme = None
        catalog.refresh()
        said = catalog.lines("Change the coffee store")
        self.assertLessEqual(len(said), 3000)
        self.assertTrue(said.startswith("coffee: Coffee store"))

    def test_uses_an_existing_one_after_the_click(self):
        c = self.ask("Aceitar Pix no pagamento", ANSWER.format(use="shop", also="team/docs, invented", new="pix"))
        self.assertIn("shop: Online store", self.prompts[0])
        self.assertLess(len(self.prompts[0]), 1500)
        self.assertEqual(len(self.prompts), 1)
        found, r = self.choice(c), created.find(c)
        self.assertEqual((r["status"], found["use"], found["also"], found["new"], found["why"]), ("question", "ana/shop", ["team/docs"], "pix", "Porque sim."))
        self.assertEqual(projects.by_id(r["project_id"])["repo"], "")  # nothing before the click
        self.assertFalse([x for x in self.calls if x[0] != "GET"])
        places.pick(c, use="ana/shop")
        r = created.find(c)
        p = projects.by_id(r["project_id"])
        self.assertEqual((r["status"], r["stage"], r["choice"], p["repo"], p["push"], projects.others(p)),
                         ("running", "analysis", None, "https://github.com/ana/shop", 1, ["team/docs"]))
        self.assertGreater(r["tokens"], 0)
        self.refused("no_task", places.pick, c, use="ana/shop")
        again = creation.start("Outra coisa", p["name"])
        self.assertEqual(created.find(again)["stage"], "analysis")  # asked once per project

    def test_a_name_in_the_request_costs_nothing(self):
        for request, use in (("Corrija o trading-bot", "ana/trading-bot"), ("Mude o repositório shop", "ana/shop")):
            self.assertEqual(self.choice(self.ask(request))["use"], use)
        self.assertEqual(core.one("SELECT COUNT(*) n FROM tasks")["n"], 0)
        self.index()
        self.assertIsNone(catalog.named("Make a shop for shoes"))  # a plain word proves nothing

    def test_creates_a_private_one(self):
        c = self.ask("Um jogo de xadrez", ANSWER.format(use="none", also="none", new="chess-game"))
        self.assertEqual((self.choice(c)["use"], self.choice(c)["new"]), (None, "chess-game"))
        self.refused("repo_name", places.pick, c, new="a/b")
        self.refused("repo_taken", places.pick, c, new="shop")
        places.pick(c, new="chess-game")
        sent = next(x[2] for x in self.calls if x[:2] == ("POST", "/user/repos"))
        self.assertEqual((sent["private"], sent["auto_init"]), (True, True))
        self.assertEqual(projects.by_id(created.find(c)["project_id"])["repo"], "https://github.com/ana/chess-game")

    def test_key_that_cannot_create(self):
        self.can_create = False
        c = self.ask("Um jogo de xadrez", ANSWER.format(use="none", also="none", new="chess"))
        reply = places.pick(c, new="chess")
        self.assertIn("visibility=private", reply["make"])
        self.assertEqual(created.find(c)["status"], "question")
        self.refused("github_unseen", places.pick, c, use=reply["name"])  # not created yet
        self.repos.append(repo("ana/chess"))
        self.empty = True
        places.pick(c, use=reply["name"])
        self.assertEqual([x[1] for x in self.calls if x[0] == "PUT"], ["/repos/ana/chess/contents/README.md"])  # a pull request needs a first commit

    def test_without_repository(self):
        c = self.ask("Um poema", ANSWER.format(use="none", also="none", new="poem"))
        places.pick(c)
        r = created.find(c)
        self.assertEqual((r["stage"], projects.by_id(r["project_id"])["repo"]), ("analysis", ""))
        self.assertEqual(places.first_stage(r["project_id"]), "analysis")

    def test_joins_the_project_the_repository_already_has(self):
        there = projects.create("Minha loja", "ana/shop")
        c = self.ask("Aceitar Pix", ANSWER.format(use="shop", also="none", new="x"))
        here = created.find(c)["project_id"]
        self.assertEqual(places.pick(c, use="ana/shop"), {"project_id": there})
        self.assertIsNone(core.one("SELECT 1 FROM projects WHERE id=?", here))
        self.assertEqual(core.one("SELECT COUNT(*) n FROM history WHERE project_id=? AND kind='request'", there)["n"], 1)
        self.assertEqual({t["project_id"] for t in core.sql("SELECT project_id FROM tasks")}, {there})

    def test_read_only_is_refused(self):
        c = self.ask("O manual", ANSWER.format(use="team/docs", also="none", new="manual"))
        self.assertIsNone(self.choice(c)["use"])
        self.refused("repo_no_push", places.pick, c, use="team/docs")

    def test_nonsense_or_no_ai_still_lets_the_owner_choose(self):
        self.assertEqual(self.choice(self.ask("Uma horta automática", "I like turtles"))["new"], "uma-horta-automatica"[4:])
        core.sql("UPDATE ais SET enabled=0")
        self.assertEqual(created.find(self.ask("Um relógio"))["status"], "question")

    def test_an_address_is_already_a_choice(self):
        c = creation.start("Mude a cor em https://github.com/ana/shop")
        self.assertEqual(created.find(c)["stage"], "analysis")

    def test_without_github_nothing_changes(self):
        github.disconnect()
        self.assertEqual(created.find(creation.start("Um poema"))["stage"], "analysis")
        self.assertFalse(places.work())

    def test_the_owner_can_stop_it(self):
        c = self.ask("Um poema", ANSWER.format(use="none", also="none", new="poem"))
        creation.cancel(c)
        self.refused("no_task", places.pick, c, new="poem")


    def test_copy_of_the_index_on_github(self):
        writes = lambda: [x for x in self.calls if x[0] != "GET"]
        self.index()
        shelf.keep()
        self.assertEqual(writes(), [])  # nothing without the owner's yes
        shelf.turn(True)
        self.assertEqual((writes()[0][2]["name"], writes()[0][2]["private"]), ("skynet-index", True))
        self.index()
        shelf.keep()
        self.assertEqual(shelf.view(), {"repo": "ana/skynet-index", "problem": None})
        self.assertIn("ana/shop: Online store\n", self.files["repositories.md"])
        self.assertNotIn("skynet-index", self.files["repositories.md"])
        self.assertNotIn("skynet-index", catalog.lines("skynet index"))
        done = len(writes())
        core.sql("UPDATE settings SET value='1' WHERE key='catalog'")
        shelf.keep()
        self.assertEqual(len(writes()), done)  # nothing changed, nothing written
        self.repos[-1]["private"] = False
        core.sql("UPDATE settings SET value='2' WHERE key='catalog'")
        core.sql("UPDATE catalog SET about='secret plan' WHERE name='ana/shop'")
        shelf.keep()
        self.assertEqual((len(writes()), shelf.view()), (done, {"repo": None, "problem": "shelf_public"}))
        self.refused("shelf_public", shelf.turn, True, "ana/skynet-index")
        self.refused("bad_request", shelf.turn, True, "ana/shop")

    def test_an_earlier_index_is_found_again(self):
        self.repos.append(repo("ana/skynet-index", shelf.ABOUT))
        self.index()
        shelf.turn(True)
        self.assertEqual((core.setting("shelf"), [x for x in self.calls if x[0] != "GET"]), ("ana/skynet-index", []))
        self.can_create = False
        shelf.turn(False)
        self.repos.pop()
        core.sql("DELETE FROM catalog")
        self.assertIn("name=skynet-index", shelf.turn(True)["make"])
        self.assertIsNone(shelf.view()["repo"])


if __name__ == "__main__":
    unittest.main()
