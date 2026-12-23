"""Opens a page made by an AI in this computer's browser, invisible and isolated, and brings back what its tests said."""
import html
import json
import os
import secrets
import shutil
import subprocess
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from checks import WINDOWS, kill

NAMES = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome", "msedge", "microsoft-edge")
PLACES = ("/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
          "/Applications/Chromium.app/Contents/MacOS/Chromium",
          r"%ProgramFiles%\Google\Chrome\Application\chrome.exe", r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
          r"%LocalAppData%\Google\Chrome\Application\chrome.exe", r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
          r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe")
# The page lives in a sandboxed frame: scripts only, another origin, no network. Only this frame around it may post, and only the report.
POLICY = ("default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval' blob:; style-src 'unsafe-inline'; img-src data: blob:; media-src data: blob:; "
          "font-src data:; worker-src blob:; frame-src 'self'; connect-src 'self'")
FRAME = """<!DOCTYPE html><meta charset="utf-8"><iframe sandbox="allow-scripts" width="1200" height="780" srcdoc="%s"></iframe>
<script>addEventListener('message', (e) => { if (e.source === frames[0] && e.data && e.data.report)
  fetch(location.pathname, { method: 'POST', body: JSON.stringify(e.data.report) }); });</script>"""


def find_browser(chosen=None):
    if chosen is False:
        return None
    if chosen:
        return shutil.which(chosen) or chosen
    found = next((p for p in map(shutil.which, NAMES) if p), None)
    return found or next((p for p in map(os.path.expandvars, PLACES) if os.path.isfile(p)), None)


def run_page(program, page, seconds=240):
    """The report of the page, or None when the browser could not run it."""
    path, done, got, served = "/" + secrets.token_urlsafe(16), threading.Event(), [], []
    content = (FRAME % html.escape(page, quote=True)).encode()

    class Local(BaseHTTPRequestHandler):
        timeout = 20

        def log_message(self, *args):
            pass

        def answer(self, code, body=b""):
            self.send_response(code)
            for k, v in (("Content-Type", "text/html; charset=utf-8"), ("Content-Length", str(len(body))), ("Content-Security-Policy", POLICY)):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path != path:
                return self.answer(404)
            served.append(1)
            self.answer(200, content)

        def do_POST(self):
            size = int(self.headers.get("Content-Length") or 0)
            if self.path != path or not 0 < size < 500_000:
                return self.answer(404)
            got.append(self.rfile.read(size))
            self.answer(200)
            done.set()

    server = ThreadingHTTPServer(("127.0.0.1", 0), Local)  # only while this page runs, at an address nobody can guess
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    temp, p = Path(tempfile.mkdtemp(prefix="skynet-page-")), None
    try:
        p = subprocess.Popen([program, "--headless=new", "--disable-gpu", "--no-first-run", "--disable-extensions", "--disable-background-networking",
                              "--mute-audio", f"--user-data-dir={temp / 'profile'}", "--window-size=1280,860", f"http://127.0.0.1:{server.server_port}{path}"],
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **({} if WINDOWS else {"start_new_session": True}))
        done.wait(seconds)
        if got:
            return json.loads(got[0])
        return {"errors": ["the page froze"]} if served and p.poll() is None else None
    except (OSError, ValueError):
        return None
    finally:
        if p:
            kill(p)
            p.wait()
        server.shutdown()
        server.server_close()
        shutil.rmtree(temp, ignore_errors=True)  # the browser may still hold a file for a moment


def test_page(server, program, page):
    """False when this browser is of no use."""
    print(f"Testing creation #{page['id']} in the browser", flush=True)
    report = run_page(program, page["html"])
    if report is None:
        print("The browser did not open. Pages will be tested on Skynet's own page instead.", flush=True)
        return False
    server.call("ran", {"id": page["id"], "run": page["run"], "report": report})
    return True
