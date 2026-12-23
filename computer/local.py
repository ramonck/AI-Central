"""Skynet whole on this computer, with no other server: its files, its page and its icon."""
import json
import os
import plistlib
import re
import shlex
import shutil
import socket
import struct
import subprocess
import sys
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path

from background import CONFIG, HERE, HOME, MAC, NAME, WINDOWS, central_environment, running, start, wait_for

SHARED = ("checks.py", "edits.py", "project.py", "readiness.py", "rules.py")  # server/install.sh copies the same
SERVER = HOME / "server"
QUIET = {"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {}


def console_python():
    return str(Path(sys.executable).with_name("python.exe")) if WINDOWS else sys.executable


def central(c, *command):
    """A command of server/central.py. Returns the last line it printed."""
    r = subprocess.run([console_python(), "-X", "utf8", str(SERVER / "central.py"), *command], env=central_environment(c), capture_output=True,
                       text=True, encoding="utf-8", errors="replace", timeout=60, **QUIET)
    if r.returncode:
        sys.exit((r.stderr or r.stdout)[-1500:])
    return r.stdout.strip().splitlines()[-1]


def computer_name():
    return re.sub(r"[^A-Za-z0-9._ -]+", "-", socket.gethostname().split(".")[0])[:60] or "computer"


def free_port(wanted):
    for port in (wanted, *range(8788, 8888)):
        with socket.socket() as s:
            if not WINDOWS:
                s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                pass
    sys.exit("No free port.")


def prepare(c):
    """Copies the server, makes sure encryption works and gives this computer its token. Data and history key stay as they are."""
    source = HERE.parent / "server"
    HOME.chmod(0o700)
    if HERE != HOME:
        shutil.rmtree(SERVER, ignore_errors=True)
        shutil.copytree(source, SERVER, ignore=shutil.ignore_patterns("data", "__pycache__", "*.sh", "*.key", "demo*"))
        for name in SHARED:
            shutil.copy(HERE / name, SERVER)
        if subprocess.run([console_python(), "-c", "import vault; vault.library() or vault.package()"], cwd=SERVER, capture_output=True, **QUIET).returncode:
            subprocess.run([console_python(), "-m", "pip", "install", "--quiet", "--disable-pip-version-check", "--require-hashes", "--only-binary", ":all:",
                            "-r", str(HERE / "crypto.txt")], check=True, **QUIET)
    c["port"] = free_port(c.get("port", 8788))
    c["server"] = f"http://127.0.0.1:{c['port']}"
    c["name"] = c.get("name") or computer_name()
    c["token"] = central(c, "token", "computer", c["name"])


def answers(c):
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(c["server"] + "/api/hello", timeout=5) as f:
            return json.load(f).get("local") is True
    except (OSError, ValueError):
        return False


def open_page():
    """The page, already signed in: a code that works once replaces the password. With a server elsewhere, just its address."""
    if not CONFIG.exists():
        return start()  # says that it is not installed
    c = json.loads(CONFIG.read_text("utf-8"))
    if not running():
        start()
    if c.get("local") and wait_for(lambda: answers(c), 40):
        webbrowser.open(f"{c['server']}/#open={central(c, 'door')}")
    else:
        webbrowser.open(c["server"])


# ---------------------------------------------------------------- the icon

def icon_places():
    if MAC:
        return [Path.home() / "Applications" / f"{NAME}.app"]
    if WINDOWS:
        ask = "[Environment]::GetFolderPath('Desktop'); [Environment]::GetFolderPath('Programs')"
        out = subprocess.run(["powershell", "-NoProfile", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8; " + ask], capture_output=True, **QUIET).stdout
        return [Path(line) / f"{NAME}.lnk" for line in out.decode("utf-8", "replace").splitlines() if line.strip()]
    return [Path.home() / ".local/share/applications" / f"{NAME.lower()}.desktop"]


def add_icon():
    picture = HOME / "icon.png"
    if (HERE.parent / "server/web/icon-512.png").exists() and HERE != HOME:
        shutil.copy(HERE.parent / f"server/web/icon-{192 if WINDOWS else 512}.png", picture)
    command = [sys.executable, str(HOME / "install.py"), "open"]
    if MAC:
        inside = icon_places()[0] / "Contents"
        for folder in ("MacOS", "Resources"):
            (inside / folder).mkdir(parents=True, exist_ok=True)
        (inside / "Info.plist").write_bytes(plistlib.dumps({
            "CFBundleName": NAME, "CFBundleIdentifier": f"{NAME.lower()}.open", "CFBundleExecutable": "open", "CFBundleIconFile": "icon",
            "CFBundlePackageType": "APPL", "CFBundleShortVersionString": "1.0", "LSUIElement": True}))
        (inside / "MacOS/open").write_text(f"#!/bin/sh\nexec {shlex.join(command)}\n", "utf-8")
        (inside / "MacOS/open").chmod(0o755)
        subprocess.run(["sips", "-s", "format", "icns", str(picture), "--out", str(inside / "Resources/icon.icns")], capture_output=True)
    elif WINDOWS:
        data = picture.read_bytes()
        (HOME / "icon.ico").write_bytes(struct.pack("<HHHBBBBHHII", 0, 1, 1, 192, 192, 0, 0, 1, 32, len(data), 22) + data)
        script = ("$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:SK_LINK); $s.TargetPath=$env:SK_PROGRAM; $s.Arguments=$env:SK_ARGUMENTS; "
                  "$s.IconLocation=$env:SK_ICON; $s.Save()")
        for link in icon_places():
            subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, **QUIET,
                           env=dict(os.environ, SK_LINK=str(link), SK_PROGRAM=str(Path(sys.executable).with_name("pythonw.exe")),
                                    SK_ARGUMENTS=subprocess.list2cmdline(command[1:]), SK_ICON=str(HOME / "icon.ico")))
    else:
        link = icon_places()[0]
        link.parent.mkdir(parents=True, exist_ok=True)
        link.write_text(f"[Desktop Entry]\nType=Application\nName={NAME}\nExec={shlex.join(command)}\nIcon={picture}\nCategories=Utility;\n", "utf-8")


def remove_icon():
    for place in icon_places():
        shutil.rmtree(place, ignore_errors=True) if place.is_dir() else place.unlink(missing_ok=True)


def remove_python():
    """The private Python that docs/install.sh or install.ps1 downloaded, if this is it."""
    own = HOME.with_name(f"{NAME}Python") if WINDOWS else HOME.with_name(f".{NAME.lower()}-python")
    if own not in Path(sys.executable).parents:
        return
    if WINDOWS:  # it cannot delete itself while it runs
        subprocess.Popen(f'cmd /c ping -n 6 127.0.0.1 >nul & rmdir /s /q "{own}"', cwd=Path.home(), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, **QUIET)
    else:
        shutil.rmtree(own, ignore_errors=True)
