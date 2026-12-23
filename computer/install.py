#!/usr/bin/env python3
"""Installs Skynet on this computer, starts it at every login without a window, stops it and uninstalls it.

python3 install.py                  asks what to do (a double click works on Windows)
python3 install.py start | stop | status | log | uninstall
"""
import getpass
import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.request
from pathlib import Path

from background import CONFIG, HERE, HOME, MAC, WINDOWS, remove_autostart, running, set_autostart, show_log, start, stop, wait_for
from install_text import say


def yes(key):
    return input(say(key)).strip().lower()[:1] in ("y", "s")


def from_store():
    """A Store Python writes to a private copy of the registry, so Windows would never see the automatic start."""
    if not WINDOWS:
        return False
    import ctypes
    size = ctypes.c_uint32(0)
    return ctypes.windll.kernel32.GetCurrentPackageFullName(ctypes.byref(size), None) != 15700  # APPMODEL_ERROR_NO_PACKAGE


def problem(server, token):
    """Ask the server about a task that does not exist: this checks address and token without taking work."""
    if not re.match(r"^https://|^http://127\.0\.0\.1(:|/|$)", server):
        return say("https")
    request = urllib.request.Request(server.rstrip("/") + "/worker/beat", b'{"id": 0}',
                                     {"Authorization": "Bearer " + token, "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=20) as f:
            json.load(f)
    except urllib.error.HTTPError as e:
        return say("rejected") if e.code == 401 else say("unreachable") + str(e)
    except (OSError, ValueError) as e:
        return say("certificates") if MAC and "CERTIFICATE_VERIFY_FAILED" in str(e) else say("unreachable") + str(e)
    return None


def ask_connection(c):
    while True:
        keep = f" [{say('keep')}]" if c.get("token") else ""
        server = input(say("server") + keep + ": ").strip() or c.get("server", "")
        question = say("token") + keep + ": "
        token = (getpass.getpass(question) if sys.stdin.isatty() else input(question)).strip() or c.get("token", "")
        wrong = problem(server, token)
        if not wrong:
            c["server"], c["token"] = server, token
            return
        print(wrong)
        if not yes("again"):
            sys.exit(1)


def ask_projects(projects):
    home = Path.home().resolve()
    while True:
        print(say("projects") + (", ".join(projects) or "-"))
        answer = input(say("folder")).strip().strip("\"'")
        if not answer:
            return
        folder = Path(answer).expanduser().resolve()
        if not folder.is_dir() or folder == home or folder in home.parents or folder == HOME or folder in HOME.parents:
            print(say("bad_folder"))
            continue
        name = re.sub(r"[^A-Za-z0-9_-]+", "-", folder.name).strip("-")[:40] or "project"
        same = [n for n, p in projects.items() if Path(p["folder"]).expanduser().resolve() == folder]
        base, n = name, 2
        while not same and name in projects:
            name, n = f"{base}-{n}", n + 1
        projects[same[0] if same else name] = {"folder": folder.as_posix(), "edit": yes("edit"), "web": yes("web"), "share": yes("share")}
        if MAC and {"Desktop", "Documents", "Downloads"} & set(folder.relative_to(home).parts[:1] if home in folder.parents else ()):
            print(say("mac"))


def install():
    if from_store():
        sys.exit(say("store"))
    old = next((p for p in (CONFIG, HERE / "config.json") if p.exists()), None)
    c = json.loads(old.read_text("utf-8-sig")) if old else {}
    ask_connection(c)
    ask_projects(c.setdefault("projects", {}))
    stop()
    HOME.mkdir(parents=True, exist_ok=True)
    if HERE != HOME:
        for f in HERE.glob("*.py"):
            shutil.copy(f, HOME)
    draft = HOME / "config.new"
    with open(os.open(draft, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:  # it stores a token
        json.dump(c, f, indent=2, ensure_ascii=False)
    draft.replace(CONFIG)
    remove_autostart()
    set_autostart()
    start()
    print(say("installed"))


def uninstall():
    stop()
    remove_autostart()
    os.chdir(Path.home())
    # Windows refuses to delete the folder until the process that worked in it is completely gone
    if not wait_for(lambda: shutil.rmtree(HOME, ignore_errors=True) or not HOME.exists(), 15):
        sys.exit(say("stuck") + f" {HOME}")
    print(say("removed"))


def status():
    print(say("on" if running() else "off" if CONFIG.exists() else "none"))


def menu():
    if not CONFIG.exists():
        return install()
    status()
    action = {"1": start, "2": stop_and_say, "3": install, "4": show_log, "5": uninstall}.get(input(say("menu")).strip())
    if action:
        action()


def stop_and_say():
    stop()
    print(say("stopped"))


COMMANDS = {"start": start, "stop": stop_and_say, "status": status, "log": show_log, "uninstall": uninstall}

if __name__ == "__main__":
    if len(sys.argv) > 1:
        if sys.argv[1] not in COMMANDS:
            sys.exit(__doc__)
        COMMANDS[sys.argv[1]]()
    else:
        try:
            menu()
        except (KeyboardInterrupt, EOFError):
            print()
        finally:
            if WINDOWS and sys.stdin.isatty():
                input("Enter")  # after a double click, the window would close before you read it
