#!/usr/bin/env python3
"""Installs Skynet on this computer, starts it at every login without a window, stops it and uninstalls it.

python3 install.py                  asks what to do (a double click works on Windows)
python3 install.py setup [ADDRESS]  what docs/install.sh and install.ps1 run: everything on this computer, or for the server at ADDRESS
python3 install.py open | ais | folders | start | stop | status | log | uninstall
"""
import contextlib
import getpass
import io
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from background import CONFIG, HERE, HOME, MAC, WINDOWS, remove_autostart, running, set_autostart, show_log, start, stop, wait_for
from install_text import say
from connect import hello, nearby, pair, problem
from local import add_icon, computer_name, open_page, prepare, remove_icon, remove_python
from programs import NAMES, TOOLS, find, install as install_program, no_plan, only_app, sign_in, signed_in
from project import git_program, missing_for_edits


def yes(key, *names):
    return input(say(key, *names)).strip().lower()[:1] in ("y", "s")


def pick_folder():
    """The system's own window to choose a folder. Typed when there is no such window."""
    if sys.stdin.isatty() and (MAC or WINDOWS):
        if MAC:
            command = ["osascript", "-e", "on run a", "-e", "POSIX path of (choose folder with prompt (item 1 of a))", "-e", "end run", say("pick")]
        else:
            command = ["powershell", "-NoProfile", "-STA", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Add-Type -A System.Windows.Forms; "
                       "$d=New-Object Windows.Forms.FolderBrowserDialog; $o=New-Object Windows.Forms.Form -Property @{TopMost=$true}; "
                       "if ($d.ShowDialog($o) -eq 'OK') {$d.SelectedPath}"]
        try:
            return subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL).stdout.decode("utf-8", "replace").strip()
        except OSError:
            pass
    return input(say("folder")).strip().strip("\"'")


def make_undoable(folder):
    """Changes need Git, so that they can be undone. Offers to install it, and to start it in a folder that has none."""
    if not git_program():
        print(say("git"))
        if yes("git_install"):
            if MAC:
                subprocess.run(["xcode-select", "--install"], capture_output=True)
                input(say("git_wait"))
            elif WINDOWS:
                subprocess.run(["winget", "install", "--id", "Git.Git", "-e", "--source", "winget", "--accept-package-agreements", "--accept-source-agreements"], shell=True)
            git_program.cache_clear()
    git = git_program()
    if git and not (folder / ".git").exists() and yes("git_start"):
        for command in (["init", "-q"], ["add", "-A"], ["-c", "user.name=skynet", "-c", "user.email=skynet@localhost", "commit", "-q", "--allow-empty", "-m", "Start"]):
            subprocess.run([git, *command], cwd=folder)


def from_store():
    """A Store Python writes to a private copy of the registry, so Windows would never see the automatic start."""
    if not WINDOWS:
        return False
    import ctypes
    size = ctypes.c_uint32(0)
    return ctypes.windll.kernel32.GetCurrentPackageFullName(ctypes.byref(size), None) != 15700  # APPMODEL_ERROR_NO_PACKAGE


def ask_connection(c):
    """Approved with one click on the page. With a token typed here only when that server is older, or the click never came."""
    if c.get("server") and not c.get("token") and hello(c["server"]):
        try:
            c["token"], c["name"] = pair(c["server"], computer_name())
            return
        except OSError as e:
            print(e)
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


PERSONAL = {"Desktop", "Documents", "Downloads"}  # whole, they hold private files; a project inside them is fine


def ask_project(c):
    """One folder, asked once. Another one is another visit: the button on the page, or `install.py folders`."""
    projects, home = c["projects"], Path.home().resolve()
    answer = pick_folder()
    if MAC and os.environ.get("TERM_PROGRAM") == "Apple_Terminal":
        subprocess.run(["open", "-a", "Terminal"], capture_output=True)  # the questions below must not wait behind another window
    if not answer:
        return
    folder = Path(answer).expanduser().resolve()
    if not folder.is_dir() or folder == home or folder in home.parents or folder == HOME or folder in HOME.parents or folder in [home / n for n in PERSONAL]:
        return print(say("bad_folder"))
    name = re.sub(r"[^A-Za-z0-9_-]+", "-", folder.name).strip("-")[:40] or "project"
    same = [n for n, p in projects.items() if Path(p["folder"]).expanduser().resolve() == folder]
    base, n = name, 2
    while not same and name in projects:
        name, n = f"{base}-{n}", n + 1
    name = same[0] if same else name
    projects.setdefault(name, {"folder": folder.as_posix(), "edit": False, "web": False, "share": False})
    if CONFIG.exists():
        write(c)  # kept, only to be read, even if the person closes the window before the answers
    edit = yes("edit")
    if edit:
        make_undoable(folder)
    projects[name] = {"folder": folder.as_posix(), "edit": edit, "web": yes("web"), "share": yes("share")}
    if MAC and PERSONAL & set(folder.relative_to(home).parts[:1] if home in folder.parents else ()):
        print(say("mac"))


def say_folders(projects):
    print(say("projects") + (", ".join(projects) or "-"))
    for name, p in projects.items():
        lack = missing_for_edits(Path(p["folder"]).expanduser()) if p.get("edit") else ""
        if lack:
            print(say("lack_" + lack, name))
    print(say("more") + f'{"& " if WINDOWS else ""}"{sys.executable}" "{HOME / "install.py"}" folders')


def connect_ais():
    """For each subscription the owner has: install the program if it is missing and sign in."""
    print(say("ais"))
    for name, label in NAMES.items():
        program = find(name)
        if program and signed_in(name, program):
            print(f"  {label}: {say('connected')}")
            continue
        if program and no_plan(name, program):  # the browser would change nothing
            print(say("no_plan", label))
            continue
        if program:
            print(f"  {label}: {say('installed_out')}")
        elif only_app(name):
            print("  " + say("only_app", label.split()[0], TOOLS[name]))
        try:
            if not yes("have_muse" if name == "muse" else "have", label):
                continue
            program = program or print(say("getting", label)) or install_program(name)
            print(say("browser", label))
            ok = program and sign_in(name, program)
            if program and not ok and not no_plan(name, program) and yes("retry", label):  # once, so that nothing goes round and round
                ok = sign_in(name, program)
            if program and not ok and no_plan(name, program):
                print(say("no_plan", label))
                continue
        except EOFError:
            return
        except KeyboardInterrupt:
            ok = False
        print(f"  {label}: {say('connected' if ok else 'not_connected')}")


def settings():
    old = next((p for p in (CONFIG, HERE / "config.json") if p.exists()), None)
    return json.loads(old.read_text("utf-8-sig")) if old else {}


def install():
    if from_store():
        sys.exit(say("store"))
    c = settings()
    if not c.get("local"):
        ask_connection(c)
    c.setdefault("projects", {})
    ask_project(c)
    save(c)
    say_folders(c["projects"])
    print(say("installed"))


def setup(address=None):
    """Nothing to know beforehand. A computer that already works for a server goes on that way."""
    c = settings()
    if address and address.rstrip("/") != c.get("server", "").rstrip("/"):
        c = {k: v for k, v in c.items() if k not in ("local", "token", "port", "name")}
        c["server"] = address
    if not c.get("server"):  # the first time: a Skynet that already exists comes before a new one
        c.update(next(({"server": a} for a in nearby() if yes("found", a)), {"local": True}))
    if not c.get("local") and not (c.get("token") and not problem(c["server"], c["token"])):
        if hello(c["server"]):  # it answers, so the token is what is wrong
            c.pop("token", None)
        ask_connection(c)
        c.setdefault("projects", {})
        with contextlib.redirect_stdout(io.StringIO()):
            save(c)  # connected from now on, even if the person closes the window before the last question
    connect_ais()
    if not c.setdefault("projects", {}) and not c.get("local"):  # here, the page has a button for it
        ask_project(c)
    save(c)
    if not c.get("local"):
        say_folders(c["projects"])
    add_icon()
    print(say("ready" if c.get("local") else "installed"))
    open_page()


def again(ask):
    """Answers in a window that the page opened, and then the worker starts over with them."""
    c = settings()
    if not CONFIG.exists():
        sys.exit(say("none"))
    c.setdefault("projects", {})
    ask(c)
    save(c)
    print(say("back"))


def write(c):
    draft = HOME / "config.new"
    with open(os.open(draft, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "w", encoding="utf-8") as f:  # it stores a token
        json.dump(c, f, indent=2, ensure_ascii=False)
    draft.replace(CONFIG)


def save(c):
    stop()
    HOME.mkdir(parents=True, exist_ok=True)
    if HERE != HOME:
        for f in HERE.glob("*.py"):
            shutil.copy(f, HOME)
    if c.get("local"):
        prepare(c)
    write(c)
    remove_autostart()
    set_autostart()
    start()


def uninstall():
    keep = ()
    if (HOME / "data").exists():
        try:
            keep = () if yes("erase") else ("data", "history.key")
        except EOFError:
            keep = ("data", "history.key")
    stop()
    remove_autostart()
    remove_icon()
    os.chdir(Path.home())

    def gone():
        for f in HOME.iterdir() if HOME.exists() else ():
            if f.name not in keep:
                shutil.rmtree(f, ignore_errors=True) if f.is_dir() else f.unlink(missing_ok=True)
        left = {f.name for f in HOME.iterdir()} if HOME.exists() else set()
        if not left:
            shutil.rmtree(HOME, ignore_errors=True)
        return left <= set(keep)

    def tried():  # Windows refuses to delete a file until the process that used it is completely gone
        try:
            return gone()
        except OSError:
            return False

    if not wait_for(tried, 15):
        sys.exit(say("stuck") + f" {HOME}")
    print(say("removed"))
    if keep:
        print(say("kept") + f" {HOME}")
    remove_python()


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


COMMANDS = {"start": start, "stop": stop_and_say, "status": status, "log": show_log, "uninstall": uninstall, "open": open_page, "setup": setup,
            "ais": lambda: again(lambda c: connect_ais()), "folders": lambda: again(ask_project)}

if __name__ == "__main__":
    if len(sys.argv) > 1:
        if sys.argv[1] not in COMMANDS:
            sys.exit(__doc__)
        COMMANDS[sys.argv[1]](*sys.argv[2:3] if sys.argv[1] == "setup" else ())
        if WINDOWS and sys.argv[1] in ("ais", "folders"):
            input("Enter")
    else:
        try:
            menu()
        except (KeyboardInterrupt, EOFError):
            print()
        finally:
            if WINDOWS and sys.stdin.isatty():
                input("Enter")  # after a double click, the window would close before you read it
