"""HTTP: connector port, web interface API, login and worker endpoints."""
import json
import re
import secrets
import threading
import time
from datetime import datetime
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler

import history
import people
import projects
import spec
from api import test_api
from core import Gone, HERE, Refused, TZ, acting, digest, lock, one, setting, sql
from costs import cap, costs, spent
from mcp import answer_mcp
from orchestrator import computers, explain, plan
from providers import PRESETS
from schedules import change_schedule, list_schedules
from tasks import cancel_task, delete_project, find_task, housekeeping, new_chat
from team import ais, connect_provider, enable_ai, pin_model, remove_ai, remove_provider, save_ai
from waiting import waiting
from workers import heartbeat, locate, next_task, report

SESSION_SECONDS = 7 * 86400  # when the person chose to stay signed in; otherwise until the browser closes, at most SHORT_SESSION
SHORT_SESSION = 12 * 3600


class Handler(BaseHTTPRequestHandler):
    server_version = "skynet"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = 30

    def log_message(self, *args):
        pass  # never log prompts or tokens

    def send(self, code, body=b"", content_type="application/json", extra=()):
        if not isinstance(body, bytes):
            body = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode()
        self.send_response(code)
        for k, v in (("Content-Type", content_type + "; charset=utf-8"), ("Content-Length", str(len(body))), ("Cache-Control", "no-store"),
                     ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"), *extra):
            self.send_header(k, v)
        if code >= 400:
            self.send_header("Connection", "close")
            self.close_connection = True
        self.end_headers()
        self.wfile.write(body)

    def fail(self, code, error, message):
        self.send(code, {"code": error, "error": message})

    def read_json(self, limit):
        """The parsed object, or None after answering with an error."""
        try:
            size = int(self.headers.get("Content-Length", ""))
        except ValueError:
            size = -1
        if not 0 <= size <= limit:
            return self.fail(413, "bad_request", "invalid size")
        try:
            data = json.loads(self.rfile.read(size) or b"{}")
        except (ValueError, RecursionError):
            data = None
        if not isinstance(data, dict):
            return self.fail(400, "bad_request", "invalid JSON")
        return data

    def bearer(self, kind):
        """(person, name of the token) or None."""
        h = self.headers.get("Authorization", "")
        return people.token_owner(h[7:].strip(), kind) if h.startswith("Bearer ") else None


class ConnectorHandler(Handler):
    def do_POST(self):
        if self.path != "/mcp":
            return self.fail(404, "not_found", "not found")
        if self.headers.get("Origin"):  # assistants call server to server; browsers have no business here
            return self.fail(403, "origin", "origin refused")
        who = self.bearer("connector")
        if not who:
            return self.fail(401, "token", "invalid token")
        data = self.read_json(100_000)
        if data is None:
            return
        with acting(who[0]):
            reply = answer_mcp(data)
        self.send(202) if reply is None else self.send(200, reply)

    def do_GET(self):
        self.fail(405 if self.path == "/mcp" else 404, "not_found", "not found")


# Every file in web/ is public and served as is: add a page file there and link it in index.html.
TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".svg": "image/svg+xml", ".png": "image/png", ".webp": "image/webp"}
PAGES = {f.name: f for f in (HERE / "web").iterdir() if f.suffix in TYPES}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; connect-src 'self'; "
       "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
sessions = {}  # digest of the cookie: (when it ends, person, the password it began with)
bad_logins = []  # (when, name)
login_lock = threading.Lock()
OPTIONS = ("project", "kind", "level", "ai", "review", "edit", "computer", "urgent")


class WebHandler(Handler):
    def signed_in(self):
        """The id of the person this browser belongs to now, or None."""
        try:
            c = SimpleCookie(self.headers.get("Cookie", "")).get("session")
        except Exception:
            return None
        with lock:
            ends, who, password = sessions.get(digest(c.value), (0, 0, None)) if c else (0, 0, None)
        p = people.find(who) if ends > time.time() else None
        return who if p and p["password"] == password else None

    def do_GET(self):
        file = PAGES.get("index.html" if self.path == "/" else self.path[1:])
        if file:
            return self.send(200, file.read_bytes(), TYPES[file.suffix], [("Content-Security-Policy", CSP)])
        if not self.path.startswith("/api/"):
            return self.fail(404, "not_found", "not found")
        if self.path == "/api/hello":  # the only thing said before signing in
            return self.send(200, {"first": bool(people.unnamed()), "demo": people.demo()})
        who = self.signed_in()
        if not who:
            return self.fail(401, "login", "log in first")
        try:
            with acting(who):  # from here on, only this person's data exists
                self.read()
        except Gone:
            self.fail(401, "login", "log in first")

    def read(self):
        if self.path == "/api/state":
            housekeeping()
            columns = "id,project,prompt,edit,origin,status,stage,executor,action,cancel,created,finished,kind,level,ai,reviewer,cost,tokens,cut,"\
                      "project_id,purpose,chat,started,live,review,verify,notes,rounds,saved,check_cost,check_tokens,"\
                      "(SELECT MAX(id) FROM messages WHERE task=tasks.id) said,"\
                      "EXISTS(SELECT 1 FROM messages WHERE task=tasks.id AND cost IS NULL AND tokens>0) unpriced"
            start = datetime.now(TZ).replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()
            m = one("SELECT COUNT(*) n, COALESCE(SUM(cost=0 AND NOT EXISTS(SELECT 1 FROM messages m WHERE m.task=tasks.id AND m.cost IS NULL AND m.tokens>0)),0) s, "
                    "COALESCE(SUM(tokens),0) t, COALESCE(SUM(check_tokens),0) ct, COALESCE(SUM(check_cost),0) cc FROM tasks WHERE status='done' AND created>=?", start)
            schedules = [dict(s, plan=s["plan"] and explain(s["plan"])) for s in list_schedules()]
            tasks = [dict(t) for t in sql(f"SELECT {columns} FROM tasks WHERE chat<2 ORDER BY id DESC LIMIT 60")]
            for t in tasks:
                t["waiting"] = waiting(find_task(t["id"])) if t["status"] == "queued" else None
            return self.send(200, {
                "now": time.time(), "computers": computers(), "ais": ais(), "schedules": schedules,
                "tasks": tasks, "costs": costs(), "me": people.me(), "projects": projects.overview(),
                "month": {"tasks": m["n"], "subscription": m["s"], "tokens": m["t"], "check_tokens": m["ct"], "check_cost": m["cc"]},
                "demo": setting("demo") == "1", "spent": spent(), "cap": cap(),
                "providers": [p["name"] for p in sql("SELECT name FROM providers ORDER BY name")]})
        m = re.fullmatch(r"/api/talk/(\d{1,12})", self.path)
        if m:
            return self.send(200, {"messages": [dict(r) for r in sql("SELECT * FROM messages WHERE task=? ORDER BY id LIMIT 200", int(m[1]))]})
        if self.path == "/api/providers":  # names only: a saved key never leaves the server
            return self.send(200, {"presets": [{"name": k, "label": label, "key_page": page, "model": model, "local": url.startswith("http:")}
                                               for k, (label, url, page, model) in PRESETS.items()]})
        m = re.fullmatch(r"/api/(project|history)/(\d{1,12})(?:\?before=(\d{1,12}))?", self.path)
        if m:
            try:
                return self.send(200, history.entry(int(m[2])) if m[1] == "history" else self.project(int(m[2]), int(m[3] or 0)))
            except Refused as e:
                return self.fail(404, e.code, str(e))
        m = re.fullmatch(r"/api/task/(\d{1,12})", self.path)
        row = m and one("SELECT result FROM tasks WHERE id=? AND chat<2", int(m[1]))
        self.send(200, {"result": row["result"]}) if row else self.fail(404, "not_found", "not found")

    def project(self, project_id, before):
        entries = history.timeline(project_id, before)
        return {"history": entries} if before else dict(projects.by_id(project_id), history=entries, draft=spec.pending(project_id))

    def do_POST(self):
        if self.path.startswith("/worker/"):
            return self.worker()
        # only this page may post: blocks requests forged by other sites
        origin = self.headers.get("Origin", "").split("://", 1)[-1]
        if self.headers.get("X-Central") != "1" or origin != self.headers.get("Host"):
            return self.fail(403, "origin", "origin refused")
        if self.path in ("/api/login", "/api/join"):
            return self.login()
        who = self.signed_in()
        if not who:
            return self.fail(401, "login", "log in first")
        d = self.read_json(100_000)
        if d is None:
            return
        try:
            with acting(who):
                reply = self.act(d)
        except Refused as e:
            return self.fail(400, e.code, str(e))
        except Gone:
            return self.fail(401, "login", "log in first")
        self.send(200, reply)

    def act(self, d):
        options = {k: d[k] for k in OPTIONS if d.get(k) not in (None, "")}
        if self.path in people.ACTIONS:
            return people.ACTIONS[self.path](d) or {"ok": True}
        if self.path == "/api/task":
            if d.get("frequency"):
                options.update(frequency=d["frequency"], hour=d.get("hour"), day=d.get("day"))
            else:
                options.update(parent=d.get("parent"), spec=d.get("spec"), **({} if options.get("project") else {"chat": True}))
            made, _, p = spec.request(d.get("prompt"), **options)
            return dict(explain(p), made=made)
        if self.path == "/api/plan":
            return explain(plan(projects.folder(options.pop("project", None), options.get("edit", False)), options.pop("kind", "text"), str(d.get("prompt", "")), **options))
        if self.path == "/api/cancel":
            cancel_task(find_task(d.get("id"))["id"])
        elif self.path == "/api/ai":
            save_ai(d.get("name"), d.get("model"), d.get("kinds"), d.get("level"), d.get("priority"), d.get("provider"), d.get("paid"),
                    test_api, d.get("price_in"), d.get("price_out"))
        elif self.path == "/api/provider":
            return {"models": connect_provider(d.get("name"), d.get("key", ""), d.get("url"))}
        elif self.path == "/api/provider/remove":
            remove_provider(d.get("name"))
        elif self.path == "/api/ai/enable":
            enable_ai(d.get("name"), d.get("enabled"))
        elif self.path == "/api/ai/model":
            pin_model(d.get("name"), d.get("model"))
        elif self.path == "/api/ai/remove":
            remove_ai(d.get("name"))
        elif self.path == "/api/project":
            return {"id": projects.create(d.get("name"), d.get("repo"), d.get("context", ""))}
        elif self.path == "/api/project/save":
            projects.save(d.get("id"), d.get("repo"), d.get("context", ""))
        elif self.path == "/api/project/delete":
            delete_project(d.get("id"))
        elif self.path == "/api/spec":
            spec.accept(d.get("id"), d.get("text"), d.get("task"))
        elif self.path == "/api/spec/answer":
            spec.answer(d.get("id"), d.get("task"), d.get("text"))
        elif self.path == "/api/spec/discard":
            spec.discard(d.get("id"))
        elif self.path == "/api/chat/new":
            new_chat()
        elif self.path == "/api/schedule":
            change_schedule(d.get("id"), d.get("action"))
        elif self.path == "/api/logout":
            c = SimpleCookie(self.headers.get("Cookie", "")).get("session")
            with lock:  # only this browser
                sessions.pop(digest(c.value), None)
        else:
            raise Refused("not_found", "not found")
        return {"ok": True}

    def login(self):
        """Sign in, or make an account with an invitation. Either way the cookie says who this browser belongs to."""
        d = self.read_json(2_000)
        if d is None:
            return
        now, name = time.time(), people.key_of(str(d.get("name", "")))
        try:
            with login_lock:  # one attempt at a time
                bad_logins[:] = [x for x in bad_logins if now - x[0] < 900]
                if sum(x[1] == name for x in bad_logins) >= 8 or len(bad_logins) >= 100:
                    return self.fail(429, "too_many", "Too many attempts. Wait 15 minutes.")
                p = people.join(d.get("code"), d.get("name"), d.get("password")) if self.path == "/api/join" else \
                    people.sign_in(d.get("name"), d.get("password"))
                if not p:
                    bad_logins.append((now, name))
                    return self.fail(401, "wrong_password", "Wrong name or password.")
        except Refused as e:
            if e.code == "bad_invite":
                bad_logins.append((now, name))
            return self.fail(400, e.code, str(e))
        keep, cookie = d.get("keep") is True, secrets.token_urlsafe(32)
        with lock:
            for k in [k for k, v in sessions.items() if v[0] < now]:
                del sessions[k]
            sessions[digest(cookie)] = (now + (SESSION_SECONDS if keep else SHORT_SESSION), p["id"], p["password"])
        age = f"Max-Age={SESSION_SECONDS}; " if keep else ""
        self.send(200, {"ok": True}, extra=[("Set-Cookie", f"session={cookie}; Path=/; {age}HttpOnly; Secure; SameSite=Strict")])

    def worker(self):
        who = self.bearer("computer")
        if not who:
            return self.fail(401, "token", "invalid token")
        d = self.read_json(2_000_000)
        if d is None:
            return
        try:
            with acting(who[0]):  # a computer serves one person
                reply = self.serve(who[1], d)
        except Refused as e:
            return self.fail(400, e.code, str(e))
        except Gone:
            return self.fail(401, "token", "invalid token")
        self.send(200, reply) if reply else self.fail(404, "not_found", "not found")

    def serve(self, pc, d):
        if self.path == "/worker/next":
            return {"task": next_task(pc, d.get("projects"), d.get("vias"))}
        if self.path == "/worker/beat":
            return {"cancel": heartbeat(pc, d.get("id"), d.get("action"), d.get("tokens"))}
        if self.path == "/worker/locate":
            return {"places": locate(pc, d.get("id"), d.get("map"))}
        if self.path == "/worker/report":
            report(pc, d.get("id"), d.get("status"), d.get("result", ""), d.get("tokens", 0), d.get("resets"),
                   d.get("problems"), d.get("diff"), d.get("tested"))
            return {"ok": True}
