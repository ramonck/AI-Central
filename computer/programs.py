"""The AI programs of this computer: where they are, installing the official ones, signing in with the owner's subscription."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

from checks import AI_KEYS
from quota import muse_plan, no_muse_plan

WINDOWS, MAC = os.name == "nt", sys.platform == "darwin"
NAMES = {"claude": "Claude", "codex": "ChatGPT", "muse": "Muse Code"}
TOOLS = {"claude": "Claude Code", "codex": "Codex", "muse": "Muse Code"}
OFFICIAL = {"claude": "https://claude.ai/install", "codex": "https://chatgpt.com/codex/install", "muse": "https://dev.meta.ai/install"}
LOGIN = {"claude": ["auth", "login"], "codex": ["login"], "muse": ["login"]}


def places(name):
    """Where the official installers put each program. A window opened before that does not have it in PATH yet."""
    if WINDOWS:
        own = Path(os.environ.get("LOCALAPPDATA", "C:/"), "Programs")
        return [Path.home() / ".local/bin/claude.exe"] if name == "claude" else [own / "OpenAI/Codex/bin/codex.exe"] if name == "codex" else \
            [own / "muse/muse.exe", own / "muse/muse.cmd"]
    found = [Path.home() / ".local/bin" / name]
    if MAC and name == "codex":  # the ChatGPT app brings it
        for apps in (Path("/Applications"), Path.home() / "Applications"):
            found += [apps / "ChatGPT.app/Contents/Resources/codex-cli/bin/codex", apps / "Codex.app/Contents/Resources/codex"]
    return found


def find(name):
    return shutil.which(name) or next((str(p) for p in places(name) if p.is_file()), None)


def only_app(name):
    """The maker's desktop app is here, which is easy to take for the program that Skynet runs."""
    apps = {"claude": "Claude", "muse": "Muse"}
    if name not in apps:
        return False
    if WINDOWS:
        return name == "claude" and Path(os.environ.get("LOCALAPPDATA", "C:/"), "AnthropicClaude").exists()
    return any((root / f"{apps[name]}.app").exists() for root in (Path("/Applications"), Path.home() / "Applications"))


def plain():
    """The environment without API keys: they would be charged per use."""
    return {k: v for k, v in os.environ.items() if k not in AI_KEYS}


def ask(program, *arguments):
    try:
        r = subprocess.run([program, *arguments], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30, env=plain(),
                           stdin=subprocess.DEVNULL)
        return r.stdout + r.stderr
    except (OSError, subprocess.SubprocessError):
        return ""


def claude_login(program):
    try:
        return json.loads(ask(program, "auth", "status"))
    except ValueError:
        return {}


def signed_in(name, program):
    """With a subscription, not with a key."""
    if name == "claude":
        now = claude_login(program)
        return now.get("loggedIn") is True and now.get("authMethod") in ("claude.ai", "oauth_token")
    return "Logged in using ChatGPT" in ask(program, "login", "status") if name == "codex" else muse_plan(program)


def no_plan(name, program):
    return name == "muse" and no_muse_plan(program)


def signed_out(name, program):
    """Only when the program says so itself: an older version may not know the question."""
    return claude_login(program).get("loggedIn") is False if name == "claude" else "Not logged in" in ask(program, "login", "status")


def install(name):
    """Runs the maker's own installer, which needs no administrator."""
    if WINDOWS:
        command = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", f"irm {OFFICIAL[name]}.ps1 | iex"]
    else:
        command = ["bash", "-o", "pipefail", "-c", f"curl -fsSL {OFFICIAL[name]}.sh | bash"]
    try:
        env = {k: v for k, v in plain().items() if k.upper() != "PSMODULEPATH"}  # from PowerShell 7, it hides commands from this older one
        subprocess.run(command, env=dict(env, CODEX_NON_INTERACTIVE="1"))
    except OSError:
        pass
    return find(name)


def sign_in(name, program):
    """Opens the browser at the maker's page. Whatever is typed goes to the program, never to Skynet."""
    try:
        code = subprocess.run([program, *LOGIN[name]], env=plain()).returncode
    except (OSError, KeyboardInterrupt) as e:
        code = type(e).__name__
    ok = signed_in(name, program)
    if not ok and not no_plan(name, program):
        print(f"  {NAMES[name]}: {' '.join(LOGIN[name])} > {code}")  # how it ended, for whoever helps this person
    return ok
