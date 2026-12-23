"""When server and computer are the same machine: opens the installer in a window of the owner's screen, to connect an AI or add a folder.
The page only opens the window. What is installed and which folders are allowed is answered there, never by the page."""
import os
import shlex
import shutil
import subprocess
import sys

from core import HERE, LOCAL, Refused

INSTALLER = HERE.parent / "install.py"


def show(what):
    if not LOCAL or what not in ("ais", "folders") or not INSTALLER.exists():
        raise Refused("bad_request", "This is only for Skynet installed on this computer.")
    command = [sys.executable, str(INSTALLER), what]
    env = {k: v for k, v in os.environ.items() if not k.startswith("SKYNET_") or k == "SKYNET_NAME"}
    try:
        if os.name == "nt":
            subprocess.Popen(command, env=env, creationflags=subprocess.CREATE_NEW_CONSOLE)
        elif sys.platform == "darwin":
            script = HERE.parent / f"{what}.command"
            script.write_text(f"#!/bin/sh\nexec {shlex.join(command)}\n", "utf-8")
            script.chmod(0o700)
            subprocess.run(["open", "-a", "Terminal", str(script)], check=True, capture_output=True, timeout=20)
        else:
            terminal = next(filter(None, map(shutil.which, ("x-terminal-emulator", "konsole", "xterm"))), None)
            if not terminal:
                raise OSError
            subprocess.Popen([terminal, "-e", *command], env=env, start_new_session=True)
    except (OSError, subprocess.SubprocessError):
        raise Refused("no_window", "Could not open the window. In a terminal, run: " + shlex.join(command)) from None


ACTIONS = {"/api/window": lambda d: show(d.get("what"))}
