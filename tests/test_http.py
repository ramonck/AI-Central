import http.client
import json
import threading
from http.server import ThreadingHTTPServer

from common import Base
import core
import mcp
import people
import routes


class Server(Base):
    """Both ports, with one person, a computer and an assistant."""

    def setUp(self):
        super().setUp()
        people.set_password(1, "a long password")
        for name, kind in (("pc", "computer"), ("muse", "connector")):
            people.rows("INSERT INTO tokens VALUES(?,1,?,?)", core.digest(name + "-token"), name, kind)
        self.servers = [ThreadingHTTPServer(("127.0.0.1", 0), h) for h in (routes.ConnectorHandler, routes.WebHandler)]
        for s in self.servers:
            s.daemon_threads = True
            threading.Thread(target=s.serve_forever, daemon=True).start()
        self.connector, self.web = (s.server_address[1] for s in self.servers)

    def tearDown(self):
        for s in self.servers:
            s.shutdown()
            s.server_close()
        super().tearDown()

    def call(self, port, method, path, body=None, **headers):
        k = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        k.request(method, path, None if body is None else json.dumps(body), {a.replace("_", "-"): b for a, b in headers.items()})
        r = k.getresponse()
        data = r.read()
        k.close()
        return r.status, data, r.getheader("Set-Cookie")

    def page(self):
        return {"X_Central": "1", "Origin": f"http://127.0.0.1:{self.web}"}


class Http(Server):
    def test_ports_are_separate(self):
        for path in ("/", "/api/state", "/worker/next"):
            self.assertEqual(self.call(self.connector, "GET", path)[0], 404)
        self.assertEqual(self.call(self.connector, "POST", "/mcp", {})[0], 401)
        self.assertEqual(self.call(self.connector, "POST", "/mcp", {}, Authorization="Bearer pc-token")[0], 401)
        self.assertEqual(self.call(self.web, "POST", "/worker/next", {}, Authorization="Bearer muse-token")[0], 401)
        self.assertEqual(self.call(self.connector, "POST", "/mcp", {}, Authorization="Bearer muse-token", Origin="https://bad.example")[0], 403)

    def test_a_page_made_by_an_ai_stays_isolated(self):
        core.sql("INSERT INTO creations(id,project_id,type,status,stage,runs,prototype,result,evals) VALUES(1,1,'app','running','check',3,'<p>old</p>','<p>made</p>','[]')")
        self.assertEqual(self.call(self.web, "GET", "/made/1/page")[0], 401)  # never without login
        cookie = self.call(self.web, "POST", "/api/login", {"name": "Ana", "password": "a long password"}, **self.page())[2].split(";")[0]
        k = http.client.HTTPConnection("127.0.0.1", self.web, timeout=10)
        self.addCleanup(k.close)
        k.request("GET", "/made/1/page", headers={"Cookie": cookie})
        r = k.getresponse()
        policy = r.getheader("Content-Security-Policy")
        self.assertEqual((r.read(), policy.split(";")[0]), (b"<p>made</p>", "sandbox allow-scripts allow-pointer-lock"))
        self.assertNotIn("allow-same-origin", policy)
        self.assertNotIn("connect-src", policy)  # falls back to default-src 'none'
        self.assertIn(b"skynetTests", self.call(self.web, "GET", "/made/1/run", Cookie=cookie)[1])
        # a computer with a browser receives it, and only an authorized one may report
        body = {"projects": [], "vias": [], "browser": True}
        page = json.loads(self.call(self.web, "POST", "/worker/next", body, Authorization="Bearer pc-token")[1])["page"]
        self.assertEqual((page["id"], page["run"]), (1, 3))
        report = {"id": 1, "run": 3, "report": {"passed": ["x"]}}
        self.assertEqual(self.call(self.web, "POST", "/worker/ran", report)[0], 401)
        self.assertIsNone(json.loads(self.call(self.web, "POST", "/worker/next", {}, Authorization="Bearer pc-token")[1])["page"])

    def test_a_project_is_downloaded_in_pieces(self):
        p = core.insert("INSERT INTO projects(name,repo,created) VALUES('Café','site',1)")
        for n in range(3):
            core.sql("INSERT INTO history(project_id,kind,author,text,created) VALUES(?,'answer','Claude',?,1)", p, f"ação {n} " * 20_000)
        self.assertEqual(self.call(self.web, "GET", f"/api/take/{p}")[0], 401)
        cookie = self.call(self.web, "POST", "/api/login", {"name": "Ana", "password": "a long password"}, **self.page())[2].split(";")[0]
        status, data, _ = self.call(self.web, "GET", f"/api/take/{p}", Cookie=cookie)
        self.assertEqual((status, data.decode().count("ação 2")), (200, 20_000))
        self.assertEqual(self.call(self.web, "GET", "/api/take/999", Cookie=cookie)[0], 404)

    def test_web_login(self):
        self.assertEqual(self.call(self.web, "GET", "/api/state")[0], 401)
        good = {"name": "Ana", "password": "a long password"}
        self.assertEqual(self.call(self.web, "POST", "/api/login", good, X_Central="1", Origin="https://bad.example")[0], 403)
        status, _, cookie = self.call(self.web, "POST", "/api/login", good, **self.page())
        self.assertEqual(status, 200)
        for flag in ("HttpOnly", "Secure", "SameSite=Strict"):
            self.assertIn(flag, cookie)
        self.openrouter()
        core.sql("UPDATE providers SET key='router-secret'")
        status, body, _ = self.call(self.web, "GET", "/api/state", Cookie=cookie.split(";")[0])
        self.assertEqual(status, 200)
        self.assertNotIn(b"router-secret", body)
        codes = [self.call(self.web, "POST", "/api/login", {"name": "Ana", "password": "x"}, **self.page())[0] for _ in range(9)]
        self.assertEqual(codes, [401] * 8 + [429])

    def test_connector(self):
        self.connect()

        def use(name, /, **a):
            body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": a}}
            r = json.loads(self.call(self.connector, "POST", "/mcp", body, Authorization="Bearer muse-token")[1])["result"]
            return r["content"][0]["text"]
        self.assertIn("Claude (haiku, included)", use("create_task", prompt="Summarize", plan_only=True))
        self.assertIn("Task #", use("create_task", prompt="Summarize"))
        self.assertIn("Scheduled", use("create_task", prompt="x", frequency="daily", hour="08:00"))
        for what in ("tasks", "ais", "schedules"):
            self.assertTrue(use("view", what=what))
        self.assertEqual(use("change", action="disable", name="Claude"), "Done.")
        self.assertLess(len(json.dumps(mcp.TOOLS)), 2500)
