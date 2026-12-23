#!/usr/bin/env python3
"""Keeps the Skynet worker, and the server when it is on this same computer, running without a window, from every login. Windows, Mac and Linux, with no administrator.

The system calls `background.py run` at login. People use install.py.
"""
import json
import os
import plistlib
import re
import shlex
import signal
import subprocess
import sys
import time
from pathlib import Path

from install_text import say

NAME = os.environ.get("SKYNET_NAME", "Skynet")  # the tests use another name, so they never touch a real installation
WINDOWS, MAC = os.name == "nt", sys.platform == "darwin"
HOME = Path(os.environ["LOCALAPPDATA"]) / NAME if WINDOWS else Path.home() / f".{NAME.lower()}"
HERE = Path(__file__).resolve().parent
CONFIG = HOME / "config.json"
LABEL = f"{NAME.lower()}.worker"
AGENT = Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist"
DESKTOP = Path.home() / ".config/autostart" / f"{LABEL}.desktop"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"


def lock(folder=HOME):
    """The running copy holds this lock, and the system frees it even after a crash. Returns None if another copy has it."""
    f = open(folder / "lock", "a+")
    try:
        if WINDOWS:
            import msvcrt
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return f
    except OSError:
        f.close()
        return None


def running():
    if not HOME.is_dir():
        return False
    f = lock()
    if f:
        f.close()
    return not f


def wait_for(condition, seconds):
    end = time.time() + seconds
    while not condition():
        if time.time() > end:
            return False
        time.sleep(0.3)
    return True


def end(p):
    """Stop the worker and the AI it may be running."""
    if p.poll() is not None:
        return
    if WINDOWS:
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True, creationflags=subprocess.CREATE_NO_WINDOW)
    else:
        p.terminate()  # the worker ends its AI before leaving
    try:
        p.wait(15)
    except subprocess.TimeoutExpired:
        p.kill()


def central_environment(c, home=HOME):
    """What server/central.py needs to work only for this computer."""
    return dict(os.environ, SKYNET_LOCAL="1", SKYNET_TZ="local", SKYNET_WEB_PORT=str(c["port"]), SKYNET_DB=str(home / "data" / "central.db"),
                SKYNET_KEY=str(home / "history.key"))


class Program:
    """One that must stay alive. When it fails, it is tried again a minute later."""

    def __init__(self, script, env=None):
        self.script, self.env, self.p, self.again = script, env, None, 0

    def alive(self):
        return bool(self.p) and self.p.poll() is None

    def care(self, log):
        if self.alive() or time.time() < self.again:
            return
        if self.p:
            self.p, self.again = None, time.time() + 60
            return
        # python.exe with a hidden console: with pythonw.exe, each AI would open a window
        python = str(Path(sys.executable).with_name("python.exe")) if WINDOWS else sys.executable
        options = {"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {}
        with open(log, "ab") as out:
            self.p = subprocess.Popen([python, "-u", "-X", "utf8", str(self.script)], cwd=HERE, stdin=subprocess.DEVNULL, env=self.env,
                                      stdout=out, stderr=subprocess.STDOUT, **options)


def run():
    """Keep the programs alive until the file `stop` appears."""
    stop, log = HERE / "stop", HERE / "log.txt"
    stop.unlink(missing_ok=True)
    held = lock(HERE)
    for _ in range(20):  # `status` holds the lock for an instant
        if held:
            break
        time.sleep(0.25)
        held = lock(HERE)
    if not held:
        return
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    programs = [Program(HERE / "worker.py")]
    try:
        c = json.loads((HERE / "config.json").read_text("utf-8-sig"))
        if c.get("local"):
            programs.insert(0, Program(HERE / "server" / "central.py", central_environment(c, HERE)))
    except (OSError, ValueError, KeyError):
        pass  # the worker says what is wrong
    try:
        while not stop.exists():
            if log.exists() and log.stat().st_size > 1_000_000 and not any(p.alive() for p in programs):
                log.replace(HERE / "log.old.txt")
            for p in programs:
                p.care(log)
            time.sleep(0.3)
    finally:
        for p in programs:
            if p.p:
                end(p.p)


# ---------------------------------------------------------------- start at login

def launchctl(*a):
    return subprocess.run(["launchctl", *a], capture_output=True, text=True)


def background_command():
    python = str(Path(sys.executable).with_name("pythonw.exe")) if WINDOWS else sys.executable
    return [python, str(HOME / "background.py"), "run"]


def set_autostart():
    if WINDOWS:
        import winreg
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            winreg.SetValueEx(key, NAME, 0, winreg.REG_SZ, subprocess.list2cmdline(background_command()))
    elif MAC:
        AGENT.parent.mkdir(parents=True, exist_ok=True)
        # macOS starts it with a minimal PATH, where claude and codex would not be found
        AGENT.write_bytes(plistlib.dumps({"Label": LABEL, "ProgramArguments": background_command(), "RunAtLoad": True,
                                          "KeepAlive": {"SuccessfulExit": False}, "StandardErrorPath": str(HOME / "log.txt"),
                                          "EnvironmentVariables": {"PATH": os.environ["PATH"]}}))
    else:
        DESKTOP.parent.mkdir(parents=True, exist_ok=True)
        DESKTOP.write_text(f"[Desktop Entry]\nType=Application\nName={NAME}\nExec={shlex.join(background_command())}\n", "utf-8")


def remove_autostart():
    if WINDOWS:
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
                winreg.DeleteValue(key, NAME)
        except FileNotFoundError:
            pass
    elif MAC:
        launchctl("bootout", f"gui/{os.getuid()}/{LABEL}")
        wait_for(lambda: launchctl("print", f"gui/{os.getuid()}/{LABEL}").returncode != 0, 10)  # it unloads a moment later
        AGENT.unlink(missing_ok=True)
    else:
        DESKTOP.unlink(missing_ok=True)


def start():
    if not CONFIG.exists():
        sys.exit(say("none"))
    if running():
        return print(say("on"))
    log = HOME / "log.txt"
    seen = log.stat().st_size if log.exists() else 0
    details = ""
    if MAC:
        domain = f"gui/{os.getuid()}"
        first = launchctl("bootstrap", domain, str(AGENT))  # fails harmlessly when it is already loaded
        second = launchctl("kickstart", f"{domain}/{LABEL}")
        details = "\n" + first.stderr + second.stderr
    else:
        options = {"creationflags": subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP} if WINDOWS else {"start_new_session": True}
        subprocess.Popen(background_command(), cwd=HOME, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **options)
    if not wait_for(running, 20):
        show_log(10)
        if MAC:
            details += "\n".join(line for line in launchctl("print", f"{domain}/{LABEL}").stdout.splitlines() if re.search("state =|exit|runs =", line))
        sys.exit(say("stuck") + details)
    # the worker's first line says which AIs and projects it found, or what is wrong
    wait_for(lambda: log.exists() and log.stat().st_size != seen, 40)
    print(say("on"))
    show_log(3, seen)  # an old failure would look new


def stop():
    if running():
        (HOME / "stop").touch()
        if not wait_for(lambda: not running(), 30):
            sys.exit(say("stuck"))
        (HOME / "stop").unlink(missing_ok=True)


def show_log(lines=30, since=0):
    """The end of the log, leaving out its first `since` bytes, unless it was started over in between."""
    log = HOME / "log.txt"
    if log.exists():
        text = log.read_bytes()
        print("\n".join(text[since if since <= len(text) else 0:].decode("utf-8", "replace").splitlines()[-lines:]))


if __name__ == "__main__" and sys.argv[1:] == ["run"]:
    run()
