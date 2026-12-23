"""HTTP: connector port, web interface API, login and worker endpoints."""
import json
import re
import time
from http.server import BaseHTTPRequestHandler

import attachments
import created
import creation
import balance
import catalog
import channels
import extras
import github
import film
import history
import media
import moving
import networks
import optimize
import pairing
import people
import places
import projects
import push
import sharing
import shelf
import spec
import studio
import window
from api import test_api
from core import Gone, HERE, LOCAL, Refused, acting, one, sql
from mcp import answer_mcp
from orchestrator import explain, plan
from providers import PRESETS
from schedules import change_schedule
from signin import SignIn
from tasks import cancel_task, delete_project, find_task, new_chat
from team import connect_provider, enable_ai, pin_model, remove_ai, remove_provider, save_ai
from pages import SANDBOX
from state import state
from uploads import Uploads
from worker_routes import Computers


class Handler(BaseHTTPRequestHandler):
    server_version = "skynet"
    sys_version = ""
    protocol_version = "HTTP/1.1"
    timeout = 30

    def parse_request(self):
        ok = super().parse_request()
        size = self.headers.get("Content-Length", "") if ok else ""
        self.unread = int(size) if size.isdecimal() and len(size) < 12 else 0  # what is still coming
        return ok

    def pull(self, size):
        data = self.rfile.read(size)
        self.unread -= len(data)
        return data

    def drain(self):
        """Take in the rest of a refused upload: closing before that makes the other side lose the answer and see a network error."""
        end = time.monotonic() + self.timeout
        try:
            while 0 < self.unread <= attachments.MAX_FILE * 2 and time.monotonic() < end and self.pull(min(self.unread, 65536)):
                pass
        except OSError:
            pass  # the other side left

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
        if code >= 400:
            self.drain()

    def stream(self, pieces, content_type, extra=()):
        """Sends a long text without ever holding all of it. In chunks, so the browser notices if it stops halfway."""
        self.send_response(200)
        for k, v in (("Content-Type", content_type + "; charset=utf-8"), ("Transfer-Encoding", "chunked"), ("Cache-Control", "no-store"),
                     ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"), *extra):
            self.send_header(k, v)
        self.end_headers()
        for data in (p.encode("utf-8", "replace") for p in pieces if p):
            self.wfile.write(b"%x\r\n%b\r\n" % (len(data), data))
        self.wfile.write(b"0\r\n\r\n")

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
            data = json.loads(self.pull(size) or b"{}")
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
TYPES = {".html": "text/html", ".css": "text/css", ".js": "text/javascript", ".svg": "image/svg+xml", ".png": "image/png", ".webp": "image/webp",
         ".webmanifest": "application/manifest+json"}
PAGES = {f.name: f for f in (HERE / "web").iterdir() if f.suffix in TYPES}
CSP = ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; media-src 'self'; connect-src 'self'; frame-src 'self'; manifest-src 'self'; "
       "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")
OPTIONS = ("attached", "project", "kind", "level", "ai", "review", "edit", "computer", "urgent")


class WebHandler(Uploads, Computers, SignIn, Handler):
    def do_GET(self):
        file = PAGES.get("index.html" if self.path == "/" else self.path[1:])
        if file:
            body = re.sub(rb" *<!-- include (\w+\.html) -->\n", lambda m: PAGES[m[1].decode()].read_bytes(), file.read_bytes())
            return self.send(200, body, TYPES[file.suffix], [("Content-Security-Policy", CSP)])
        if not self.path.startswith(("/api/", "/made/")):
            return self.fail(404, "not_found", "not found")
        if self.path == "/api/hello":  # the only thing said before signing in
            return self.send(200, {"first": bool(people.unnamed()), "demo": people.demo(), "local": LOCAL})
        who = self.signed_in()
        if not who:
            return self.fail(401, "login", "log in first")
        try:
            with acting(who):  # from here on, only this person's data exists
                self.read()
        except Refused as e:
            self.fail(404, e.code, str(e))
        except Gone:
            self.fail(401, "login", "log in first")

    def read(self):
        if self.path.startswith("/made/"):  # by an AI: the sandbox gives it another origin and no network, so it cannot reach this page or the session
            m = re.fullmatch(r"/made/(\d{1,12})/video", self.path)
            made = film.file_of(int(m[1])) if m else created.page_at(self.path)
            if m and made:
                return media.send_file(self, made, "video/mp4")
            return self.send(200, made.encode(), "text/html", [("Content-Security-Policy", SANDBOX)]) if made else self.fail(404, "not_found", "not found")
        if self.path == "/api/state":
            return self.send(200, state())
        m = re.fullmatch(r"/api/talk/(\d{1,12})", self.path)
        if m:
            return self.send(200, {"messages": [dict(r) for r in sql("SELECT * FROM messages WHERE task=? ORDER BY id LIMIT 200", int(m[1]))]})
        if self.path == "/api/providers":  # names only: a saved key never leaves the server
            return self.send(200, {"presets": [{"name": k, "label": label, "key_page": page, "model": model, "local": url.startswith("http:")}
                                               for k, (label, url, page, model) in PRESETS.items()]})
        m = re.fullmatch(r"/api/file/(\d{1,12})", self.path)
        if m:
            return self.send_attached(int(m[1]))
        if self.path == "/api/news":
            return self.send(200, dict(push.news(), lang=people.me()["lang"] or "en"))
        if self.path == "/api/about":
            return self.send(200, {"text": moving.about(), "push_key": push.public_key()})
        m = re.fullmatch(r"/api/take/(\d{1,12})", self.path)
        if m:
            try:
                return self.stream(moving.take(int(m[1])), "text/markdown", [("Content-Disposition", 'attachment; filename="skynet.md"')])
            except Refused as e:
                return self.fail(404, e.code, str(e))
        if self.path == "/api/github":  # the key itself never leaves the server
            try:
                return self.send(200, catalog.repositories())
            except Refused as e:
                return self.fail(400, e.code, str(e))
        m = re.fullmatch(r"/api/post/(\d{1,12})", self.path)
        if m:
            file = channels.file_of(int(m[1]))
            return media.send_file(self, file, "image/jpeg" if file.suffix == ".jpg" else "video/mp4") if file else self.fail(404, "not_found", "not found")
        if self.path.startswith("/api/shared/"):
            return self.send(200, sharing.read(self.path))
        m = re.fullmatch(r"/api/(project|history|creation)/(\d{1,12})(?:\?before=(\d{1,12}))?", self.path)
        if m:
            return self.send(200, created.detail(int(m[2])) if m[1] == "creation" else history.entry(int(m[2])) if m[1] == "history" else self.project(int(m[2]), int(m[3] or 0)))
        m = re.fullmatch(r"/api/task/(\d{1,12})", self.path)
        row = m and one("SELECT result FROM tasks WHERE id=? AND chat<2", int(m[1]))
        self.send(200, {"result": row["result"]}) if row else self.fail(404, "not_found", "not found")

    def project(self, project_id, before):
        entries = history.timeline(project_id, before)
        return {"history": entries} if before else dict(optimize.view(project_id), history=entries, draft=spec.pending(project_id), guests=sharing.guests(project_id))

    def do_POST(self):
        if self.path.startswith("/worker/"):
            return self.worker()
        # only this page may post: blocks requests forged by other sites
        origin = self.headers.get("Origin", "").split("://", 1)[-1]
        if self.headers.get("X-Central") != "1" or origin != self.headers.get("Host"):
            return self.fail(403, "origin", "origin refused")
        if self.path in ("/api/login", "/api/join"):
            return self.login()
        if self.path == "/api/open":
            return self.enter()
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

    def act(self, d):
        options = {k: d[k] for k in OPTIONS if d.get(k) not in (None, "")}
        for actions in (people.ACTIONS, moving.ACTIONS, push.ACTIONS, sharing.ACTIONS, window.ACTIONS, pairing.ACTIONS, extras.ACTIONS, places.ACTIONS, shelf.ACTIONS):
            if self.path in actions:
                return actions[self.path](d) or {"ok": True}
        if self.path == "/api/task":
            if d.get("frequency"):
                options.update(frequency=d["frequency"], hour=d.get("hour"), day=d.get("day"))
            else:
                options.update(parent=d.get("parent"), spec=d.get("spec"), **({} if options.get("project") else {"chat": True}))
            if options.get("project"):
                projects.linked(d.get("prompt"), options["project"])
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
        elif self.path == "/api/balance":
            balance.switch(d.get("on"))
        elif self.path == "/api/ai/remove":
            remove_ai(d.get("name"))
        elif self.path.startswith("/api/creation"):
            return creation.act(self.path[13:], d)
        elif self.path == "/api/project":
            return {"id": projects.create(d.get("name"), d.get("repo"), d.get("context", ""))}
        elif self.path == "/api/project/save":
            projects.save(d.get("id"), d.get("repo"), d.get("context", ""))
        elif self.path == "/api/project/prepare":
            optimize.act(d.get("what"), d.get("id"))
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
