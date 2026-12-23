#!/usr/bin/env python3
"""Skynet worker: runs on your Windows, Mac or Linux computer, fetches tasks and calls Claude Code, Codex (ChatGPT) or Muse Code.

It only makes outgoing connections. Folders and permissions come from this computer's
config.json: nothing the server sends can widen them.
"""
import json
import re
import signal
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from browser import find_browser, test_page
from checks import RUNNING, kill
from commands import codex_features, codex_refuses, codex_web_model, muse_ready
from job import chore, execute
from programs import find, signed_out
from project import git_program, github_name, missing_for_edits, redact
from quota import Reader, muse_plan, no_muse_plan

HERE = Path(__file__).resolve().parent
CAN = ["measure", "undo", "rules"]  # what this version does besides running AIs


def load_config():
    path = HERE / "config.json"
    if not path.exists():
        sys.exit("config.json is missing. Copy config.example.json and fill it in.")
    c = json.loads(path.read_text("utf-8-sig"))
    if not re.match(r"^https://|^http://127\.0\.0\.1(:|/|$)", c["server"]):
        sys.exit("The server address must start with https://")
    home = Path.home().resolve()
    for name, p in c.get("projects", {}).items():
        folder = Path(p["folder"]).expanduser().resolve()
        if not folder.is_dir():
            sys.exit(f"The folder of project {name} does not exist: {folder}")
        if folder == home or folder in home.parents:
            sys.exit(f"{name}: use the project folder, not your home folder or the whole disk.")
        if HERE == folder or folder in HERE.parents:
            sys.exit(f"{name}: keep the worker outside your projects, because it stores a token.")
        p["folder"], p["edit"], p["share"] = folder, p.get("edit") is True, p.get("share") is True
        p["why"] = missing_for_edits(folder) if p["edit"] else ""
        if p["why"]:
            p["edit"] = False
            print(f"Note: {name} is read-only, because " + ("Git is not installed" if p["why"] == "git" else "it is not a Git repository") + " (changes could not be undone).")
        if not isinstance(p.get("check", ""), str):
            sys.exit(f"{name}: check must be the test command, such as \"npm test\".")
    c.setdefault("projects", {})
    c["parallel"] = min(8, max(1, int(c.get("parallel", 3))))
    return c


def offered(projects):
    """What the server may know of each project."""
    return [{"name": n, "edit": p["edit"], "share": p["share"], "patch": p["edit"] and p["share"], "github": github_name(p["folder"]), "why": p["why"]} for n, p in projects.items()]


def look_again(projects):
    """Git may have been installed after this program started. True when a folder may now be changed, as its owner had allowed."""
    git_program.cache_clear()
    before = [p["why"] for p in projects.values()]
    for p in projects.values():
        if p["why"]:
            p["why"] = missing_for_edits(p["folder"])
            p["edit"] = not p["why"]
    return before != [p["why"] for p in projects.values()]


class Server:
    def __init__(self, c):
        self.base, self.token = c["server"].rstrip("/"), c["token"]

    def call(self, route, data, timeout=20):
        r = urllib.request.Request(self.base + "/worker/" + route, json.dumps(data).encode(),
                                   {"Authorization": "Bearer " + self.token, "Content-Type": "application/json"})
        with urllib.request.urlopen(r, timeout=timeout) as f:
            return json.load(f)


def main():
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))  # leaves through `finally`, which ends the AI too
    c = load_config()
    programs = {v: c.get(v) or find(v) for v in ("claude", "codex", "muse") if c.get(v) is not False}
    programs = {v: path for v, path in programs.items() if path}
    for v in [v for v in ("claude", "codex") if v in programs and signed_out(v, programs[v])]:
        print(f"Note: {v} is not signed in with a subscription, so it will not be used.")
        del programs[v]
    if "codex" in programs:
        c["codex_off"] = codex_features(programs["codex"])
        if c["codex_off"] is None:
            print("Note: this Codex version cannot switch its terminal off, so ChatGPT will not be used.")
            del programs["codex"]
        else:
            refused = codex_refuses(programs["codex"], c["codex_off"])
            if refused:
                print("Note: ChatGPT will not be used, because this Codex version refuses an option Skynet needs. Update the ChatGPT app or Codex.", refused)
                del programs["codex"]
            else:
                c["codex_web"] = codex_web_model(programs["codex"])
    if "muse" in programs and not (muse_ready(programs["muse"]) and muse_plan(programs["muse"])):
        print("Note: Muse Code will not be used. This account has no Muse Code plan: https://dev.meta.ai/docs/muse-code/subscriptions" if no_muse_plan(programs["muse"]) else
              "Note: Muse Code will not be used. It needs a recent version, signed in with a subscription (muse login), not an API key.")
        del programs["muse"]
    browser = find_browser(c.get("browser"))
    if not programs and not browser and not any(p["share"] for p in c["projects"].values()):
        sys.exit("Nothing to do here: install Claude Code, Codex or Muse Code and log in, or mark a project as shared for API AIs.")
    server, failures, c["reader"] = Server(c), 0, Reader(programs, c.get("codex_off"))
    hello = {"projects": offered(c["projects"]), "vias": [*programs, *(["pictures"] if {"claude", "codex"} & set(programs) else [])],
             "browser": bool(browser), "slots": c["parallel"], "can": CAN}
    places = threading.Semaphore(c["parallel"])
    print(f"Worker running. AIs: {', '.join(programs) or 'none (API AIs only)'}. Projects: {', '.join(c['projects']) or 'none'}. Ctrl+C to stop.", flush=True)
    looked = time.monotonic()
    while True:
        if time.monotonic() - looked > 60 and any(p["why"] for p in c["projects"].values()):
            looked = time.monotonic()
            if look_again(c["projects"]):
                hello["projects"] = offered(c["projects"])
        places.acquire()  # with every place taken, each task tells the server that this computer is alive
        try:
            answer, failures = server.call("next", dict(hello, quotas=c["reader"].take())), 0
            t, page = answer["task"], answer.get("page")
            if page:
                places.release()
                hello["browser"] = test_page(server, browser, page)
                continue
        except urllib.error.HTTPError as e:
            if e.code == 401:
                sys.exit("The server rejected this computer's token.")
            t = None
        except (OSError, ValueError) as e:
            t, failures = None, failures + 1
            if failures == 2:  # once alone is normal: a server on this same computer may still be starting
                print(f"Cannot reach the server ({e}). Retrying.", flush=True)
        if t:
            threading.Thread(target=attend, args=(server, c, programs, t, places), daemon=True).start()
        else:
            places.release()
            time.sleep(5)


def attend(server, c, programs, t, places):
    """One task from start to report, in its own thread."""
    try:
        if t["via"] == "chore":
            try:
                found = chore(c, t)
            except Exception as e:
                found = {"error": f"{type(e).__name__}: {redact(str(e))}"[:300]}
            return tell(server, "chore", {"id": t["id"], "found": found})
        print(f"Task #{t['id']} ({t['via']}, {t['level']})", flush=True)
        try:
            status, text, tokens, resets, checks = execute(server, c, programs, t)
        except Exception as e:
            status, text, tokens, resets, checks = "failed", f"Worker error: {type(e).__name__}: {redact(str(e))}", 0, None, {}
        tell(server, "report", {"id": t["id"], "status": status, "result": text, "tokens": tokens, "resets": resets, "quota": c.pop("quota", None),
                               "limit": c.get("limit", {}).pop(t["id"], None), **checks})
        c["reader"].soon()
        print(f"Task #{t['id']}: {status}", flush=True)
    finally:
        places.release()


def tell(server, route, data):
    for pause in (0, 5, 15, 30, 40):
        time.sleep(pause)
        try:
            return server.call(route, data)
        except (OSError, ValueError):
            pass


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        for p in list(RUNNING):
            kill(p)
