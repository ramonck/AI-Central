"""HTTP: connector port, web interface API, login and worker endpoints."""
import json
import re
import shutil
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler
from urllib.parse import quote

import attachments
import created
import creation
import channels
import github
import history
import media
import networks
import people
import projects
import spec
import studio
from api import test_api
from core import Gone, HERE, Refused, TZ, acting, one, setting, sql
from costs import cap, costs, record_quota, spent
from mcp import answer_mcp
from orchestrator import computers, explain, plan
from providers import PRESETS
from rates import rate
from schedules import change_schedule, list_schedules
from signin import SignIn
from tasks import cancel_task, delete_project, find_task, housekeeping, new_chat
from team import ais, connect_provider, enable_ai, pin_model, remove_ai, remove_provider, save_ai
from pages import SANDBOX
from waiting import waiting
from workers import heartbeat, locate, next_task, picture, report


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
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; media-src 'self'; connect-src 'self'; frame-src 'self'; "
       "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
OPTIONS = ("attached", "project", "kind", "level", "ai", "review", "edit", "computer", "urgent")


class WebHandler(SignIn, Handler):
    def do_GET(self):
        file = PAGES.get("index.html" if self.path == "/" else self.path[1:])
        if file:
            body = re.sub(rb"<!-- include (\w+\.html) -->\n", lambda m: PAGES[m[1].decode()].read_bytes(), file.read_bytes())
            return self.send(200, body, TYPES[file.suffix], [("Content-Security-Policy", CSP)])
        if not self.path.startswith(("/api/", "/made/")):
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
        if self.path.startswith("/made/"):  # by an AI: the sandbox gives it another origin and no network, so it cannot reach this page or the session
            made = created.page_at(self.path)
            return self.send(200, made.encode(), "text/html", [("Content-Security-Policy", SANDBOX)]) if made else self.fail(404, "not_found", "not found")
        if self.path == "/api/state":
            housekeeping()
            columns = "id,project,prompt,edit,origin,status,stage,executor,action,cancel,created,finished,kind,level,ai,reviewer,cost,tokens,cut,"\
                      "project_id,purpose,chat,creation,step,started,live,review,verify,notes,rounds,saved,check_cost,check_tokens,"\
                      "(SELECT MAX(id) FROM messages WHERE task=tasks.id) said,"\
                      "EXISTS(SELECT 1 FROM messages WHERE task=tasks.id AND cost IS NULL AND tokens>0) unpriced"
            start = datetime.now(TZ).replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()
            m = one("SELECT COUNT(*) n, COALESCE(SUM(cost=0 AND NOT EXISTS(SELECT 1 FROM messages m WHERE m.task=tasks.id AND m.cost IS NULL AND m.tokens>0)),0) s, "
                    "COALESCE(SUM(tokens),0) t, COALESCE(SUM(check_tokens),0) ct, COALESCE(SUM(check_cost),0) cc FROM tasks WHERE status='done' AND created>=?", start)
            schedules = [dict(s, plan=s["plan"] and explain(s["plan"])) for s in list_schedules()]
            tasks = [dict(t) for t in sql(f"SELECT {columns} FROM tasks WHERE chat<2 ORDER BY id DESC LIMIT 60")]
            given = attachments.named("task", [t["id"] for t in tasks])
            for t in tasks:
                t["attached"] = given.get(t["id"], [])
                t["waiting"] = waiting(find_task(t["id"])) if t["status"] == "queued" else None
            return self.send(200, {
                "now": time.time(), "computers": [c for c in computers() if c["name"] != github.HERE], "ais": ais(), "schedules": schedules,
                "tasks": tasks, "costs": costs(), "me": people.me(), "projects": projects.overview(), "creations": created.overview(),
                "month": {"tasks": m["n"], "subscription": m["s"], "tokens": m["t"], "check_tokens": m["ct"], "check_cost": m["cc"]},
                "demo": setting("demo") == "1", "spent": spent(), "cap": cap(), "dollar": rate(),
                "channels": channels.state(), "providers": [p["name"] for p in sql("SELECT name FROM providers ORDER BY name")]})
        m = re.fullmatch(r"/api/talk/(\d{1,12})", self.path)
        if m:
            return self.send(200, {"messages": [dict(r) for r in sql("SELECT * FROM messages WHERE task=? ORDER BY id LIMIT 200", int(m[1]))]})
        if self.path == "/api/providers":  # names only: a saved key never leaves the server
            return self.send(200, {"presets": [{"name": k, "label": label, "key_page": page, "model": model, "local": url.startswith("http:")}
                                               for k, (label, url, page, model) in PRESETS.items()]})
        m = re.fullmatch(r"/api/file/(\d{1,12})", self.path)
        if m:
            return self.send_attached(int(m[1]))
        if self.path == "/api/github":  # the key itself never leaves the server
            try:
                return self.send(200, github.repositories())
            except Refused as e:
                return self.fail(400, e.code, str(e))
        m = re.fullmatch(r"/api/post/(\d{1,12})", self.path)
        if m:
            file = channels.file_of(int(m[1]))
            return media.send_file(self, file, "image/jpeg" if file.suffix == ".jpg" else "video/mp4") if file else self.fail(404, "not_found", "not found")
        m = re.fullmatch(r"/api/(project|history|creation)/(\d{1,12})(?:\?before=(\d{1,12}))?", self.path)
        if m:
            try:
                return self.send(200, created.detail(int(m[2])) if m[1] == "creation" else history.entry(int(m[2])) if m[1] == "history" else self.project(int(m[2]), int(m[3] or 0)))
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
        d = {} if self.path == "/api/file" else self.read_json(100_000)
        if d is None:
            return
        try:
            with acting(who):
                reply = self.receive() if self.path == "/api/file" else self.act(d)
        except Refused as e:
            return self.fail(400, e.code, str(e))
        except Gone:
            return self.fail(401, "login", "log in first")
        except OSError:  # the upload stopped halfway
            return self.fail(400, "bad_request", "the upload stopped")
        self.send(200, reply)

    def receive(self):
        size = self.headers.get("Content-Length", "")
        return attachments.receive(self.rfile, int(size) if size.isdigit() and len(size) < 12 else 0, self.headers.get("X-Name"))

    def send_attached(self, file_id):
        try:
            f, file, kind = attachments.original(file_id)
        except (Refused, OSError):
            return self.fail(404, "not_found", "not found")
        with file:
            self.send_response(200)
            for k, v in (("Content-Type", kind), ("Content-Length", str(f["size"])), ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                         ("Content-Security-Policy", "default-src 'none'; sandbox"),  # it came from outside: it never opens as a page of Skynet
                         ("Content-Disposition", ("inline" if f["kind"] == "image" else "attachment") + "; filename*=UTF-8''" + quote(f["name"], safe=""))):
                self.send_header(k, v)
            self.end_headers()
            shutil.copyfileobj(file, self.wfile, 65536)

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
            options["see"] = any(f["pictures"] for f in attachments.carried(options.pop("attached", None), d.get("parent")))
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
        elif self.path.startswith("/api/creation"):
            return creation.act(self.path[13:], d)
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
        elif self.path == "/api/github":
            return {"login": github.connect(d.get("token"))}
        elif self.path == "/api/github/forget":
            github.disconnect()
        elif self.path == "/api/file/remove":
            attachments.forget(d.get("id"))
        elif self.path == "/api/chat/new":
            new_chat()
        elif self.path == "/api/schedule":
            change_schedule(d.get("id"), d.get("action"))
        elif self.path == "/api/channel":
            return {"id": channels.save_channel(d)}
        elif self.path == "/api/channel/action":
            channels.change_channel(d.get("id"), d.get("action"))
        elif self.path == "/api/studio":
            studio.save_studio(d)
        elif self.path == "/api/account/start":
            return {"address": networks.start(d.get("network"), d.get("client"), d.get("secret"))}
        elif self.path == "/api/account/finish":
            networks.finish(d.get("address"))
        elif self.path == "/api/account/instagram":
            networks.connect_instagram(d.get("token"))
        elif self.path == "/api/account/remove":
            networks.remove_account(d.get("id"))
        elif self.path == "/api/media":
            networks.set_media_url(d.get("address"))
        elif self.path == "/api/logout":
            self.sign_out()
        else:
            raise Refused("not_found", "not found")
        return {"ok": True}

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
            task = next_task(pc, d.get("projects"), d.get("vias"))
            return {"task": task, "page": creation.next_page() if d.get("browser") is True and not task else None}
        if self.path == "/worker/ran":
            return creation.act("/ran", d)
        if self.path == "/worker/beat":
            return {"cancel": heartbeat(pc, d.get("id"), d.get("action"), d.get("tokens"))}
        if self.path == "/worker/picture":
            return {"picture": picture(pc, d.get("id"), d.get("n"))}
        if self.path == "/worker/locate":
            return {"places": locate(pc, d.get("id"), d.get("map"))}
        if self.path == "/worker/report":
            record_quota("claude", d.get("quota"))
            report(pc, d.get("id"), d.get("status"), d.get("result", ""), d.get("tokens", 0), d.get("resets"),
                   d.get("problems"), d.get("diff"), d.get("tested"))
            return {"ok": True}
