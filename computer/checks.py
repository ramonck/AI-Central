"""Free checks after an AI changed files: what changed, broken syntax and the project's own tests. No AI, no tokens."""
import ast
import json
import os
import shlex
import shutil
import signal
import subprocess
import tempfile
import time

from project import git_program, hidden, redact

WINDOWS = os.name == "nt"
AI_KEYS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN", "OPENAI_API_KEY", "CODEX_API_KEY", "META_API_KEY")
MAX_DIFF = 24_000
RUNNING = set()  # programs to stop when the worker closes


def kill(p):
    if p.poll() is not None:
        return
    if WINDOWS:
        subprocess.run(["taskkill", "/PID", str(p.pid), "/T", "/F"], capture_output=True)
    else:
        try:
            os.killpg(p.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def git(folder, *args):
    """Output of a Git command that changes no file, or None."""
    program = git_program()
    if not program:
        return None
    try:
        r = subprocess.run([program, "-c", "core.fsmonitor=false", "-c", "core.quotepath=false", "-c", "user.name=skynet", "-c",
                            "user.email=skynet@localhost", *args], cwd=folder, capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None


def untracked(folder):
    found = {}
    for name in filter(None, (git(folder, "ls-files", "-z", "-o", "--exclude-standard") or "").split("\0")):
        try:
            s = (folder / name).lstat()
            found[name] = (s.st_mtime_ns, s.st_size)
        except OSError:
            pass
    return found


def snapshot(folder):
    """Remember the files as they are, with the owner's unsaved work, so that only the AI's changes are shown later."""
    base = git(folder, "stash", "create")  # writes a loose commit; touches neither the files nor the stash list
    base = (base or "").strip() or (git(folder, "rev-parse", "HEAD") or "").strip()
    return (base, untracked(folder)) if base else None


def changes(folder, before):
    """(changed files, readable diff with secrets removed)."""
    base, old = before
    names = [n for n in (git(folder, "diff", "--name-only", "--relative", "-z", base) or "").split("\0") if n and not hidden(n)]
    new = [n for n, mark in untracked(folder).items() if old.get(n) != mark and not hidden(n)]
    names = [n for n in names if n not in old or n in new]
    text = git(folder, "diff", "--no-ext-diff", "--no-textconv", "--no-color", "--relative", base, "--", *names) or "" if names else ""
    for name in new:
        path = folder / name
        if name not in names and not path.is_symlink():
            try:
                text += f"\nnew file {name}\n{path.read_text('utf-8')[:6000]}\n"
            except (OSError, UnicodeDecodeError):
                text += f"\nnew file {name} (not text)\n"
    text = redact(text)
    return sorted({*names, *new}), text if len(text) <= MAX_DIFF else text[:MAX_DIFF] + "\n(cut)"


def broken(name, text):
    try:
        if name.endswith(".py"):
            ast.parse(text)
        elif name.endswith(".json"):
            json.loads(text)
    except SyntaxError as e:
        return f"line {e.lineno}: {e.msg}"
    except (ValueError, RecursionError, MemoryError) as e:
        return str(e)[:200]
    return ""


def syntax(folder, before, names):
    """Files that were valid and are not any more. New files are left out: they may be made for another Python version."""
    problems = []
    for name in names:
        if not name.endswith((".py", ".json")):
            continue
        old = git(folder, "show", f"{before[0]}:./{name}")
        try:
            new = (folder / name).read_text("utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if old is not None and not broken(name, old) and broken(name, new):
            problems.append(f"{name} is broken, {broken(name, new)}")
    return "\n".join(problems)


def run_tests(folder, command, beat, minutes=5):
    """Runs the command the owner wrote in config.json. Returns (passed, last lines). beat() is True when the task was cancelled."""
    args = shlex.split(command, posix=not WINDOWS)
    if WINDOWS:  # this mode keeps the backslashes of paths, but also the quotes
        args = [a[1:-1] if len(a) > 1 and a[0] == a[-1] and a[0] in "\"'" else a for a in args]
    args[0] = shutil.which(args[0]) or args[0]
    env = {k: v for k, v in os.environ.items() if k not in AI_KEYS} | {"PYTHONDONTWRITEBYTECODE": "1"}
    with tempfile.TemporaryFile() as out:
        try:
            p = subprocess.Popen(args, cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT,
                                 **({} if WINDOWS else {"start_new_session": True}))
        except OSError as e:
            return None, f"The test command did not start: {e.strerror}."
        RUNNING.add(p)
        deadline, stopped = time.time() + 60 * minutes, False
        while True:
            try:
                p.wait(5)
                break
            except subprocess.TimeoutExpired:
                stopped = beat() or time.time() > deadline
                if stopped:
                    kill(p)
                    p.wait()
                    break
        RUNNING.discard(p)
        size = out.seek(0, os.SEEK_END)
        out.seek(max(0, size - 6000))
        text = redact(out.read().decode("utf-8", "replace"))[-1500:].strip()
    if stopped:
        return None, "The tests were stopped or took too long."
    return p.returncode == 0, text
