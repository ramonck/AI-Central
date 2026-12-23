import http.client
import json
import threading
from http.server import ThreadingHTTPServer

from common import Base
import core
import mcp
import routes


class Http(Base):
    def setUp(self):
        super().setUp()
        salt = "00" * 16
        core.sql("INSERT INTO settings VALUES('password',?)", f"{salt}:{core.hash_password('a long password', salt)}")
        for name, kind in (("pc", "computer"), ("muse", "connector")):
            core.sql("INSERT INTO tokens VALUES(?,?,?)", name, kind, core.digest(name + "-token"))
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

    def test_ports_are_separate(self):
        for path in ("/", "/api/state", "/worker/next"):
            self.assertEqual(self.call(self.connector, "GET", path)[0], 404)
        self.assertEqual(self.call(self.connector, "POST", "/mcp", {})[0], 401)
        self.assertEqual(self.call(self.connector, "POST", "/mcp", {}, Authorization="Bearer pc-token")[0], 401)
        self.assertEqual(self.call(self.web, "POST", "/worker/next", {}, Authorization="Bearer muse-token")[0], 401)
        self.assertEqual(self.call(self.connector, "POST", "/mcp", {}, Authorization="Bearer muse-token", Origin="https://bad.example")[0], 403)

    def test_web_login(self):
        self.assertEqual(self.call(self.web, "GET", "/api/state")[0], 401)
        good = {"password": "a long password"}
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
        codes = [self.call(self.web, "POST", "/api/login", {"password": "x"}, **self.page())[0] for _ in range(9)]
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
