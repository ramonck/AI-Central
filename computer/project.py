"""What the AIs see of a project: file list, map, excerpts and secret removal."""
import os
import re
import shutil
import subprocess
import sys
from functools import lru_cache
from pathlib import Path

SECRETS = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)"
    r"|\b(?:sk|pk|rk)[-_][A-Za-z0-9_-]{16,}|\bgh[pousr]_[A-Za-z0-9]{20,}|\bgithub_pat_[A-Za-z0-9_]{20,}"
    r"|\bAKIA[0-9A-Z]{16}\b|\bAIza[A-Za-z0-9_-]{30,}|\bxox[a-z]-[A-Za-z0-9-]{10,}"
    r"|\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}"
    r"|(?<=://)[^\s/:@]+:[^\s/@]+(?=@)", re.S)
FIELDS = re.compile(r"(?i)\b([a-z0-9_]*(?:senha|contrasena|password|passwd|secret|token|api_?key)[\"']?\s*[=:]\s*[\"']?)([^\s\"',;]{6,})")

SKIP = {"node_modules", "dist", "build", "vendor", "venv", "__pycache__", "target", "coverage", ".next", ".nuxt", ".venv", ".cache"}
HEAVY = re.compile(r"(\.(lock|log|map|min\.js|min\.css)|(^|/)(package-lock\.json|npm-shrinkwrap\.json|pnpm-lock\.yaml|go\.sum))$", re.I)  # long, and never useful to an AI
SENSITIVE = re.compile(r"(^|/)\.env|\.(pem|key|p12|pfx)$|(^|/)id_(rsa|ed25519)", re.I)
SYMBOL = re.compile(r"^(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:def|class|function|func|fn|interface|struct)\s+([A-Za-z_]\w*)", re.M)
CODE = {".py", ".js", ".mjs", ".ts", ".tsx", ".jsx", ".go", ".rs", ".php", ".java", ".kt", ".swift", ".rb", ".cs"}


@lru_cache(None)
def git_program():
    """Where Git is, or None. On a Mac without Apple's developer tools, `git` is only a stand-in that opens a window at every call."""
    places = [shutil.which("git")]
    if os.name == "nt":  # just installed: this process still has the old PATH
        places += [str(Path(os.environ.get(root, "C:/"), "Git/cmd/git.exe")) for root in ("ProgramFiles", "LOCALAPPDATA")]
        places.append(str(Path(os.environ.get("LOCALAPPDATA", "C:/"), "Programs/Git/cmd/git.exe")))
    path = next((p for p in places if p and Path(p).exists()), None)
    if path == "/usr/bin/git" and sys.platform == "darwin" and subprocess.run(["xcode-select", "-p"], capture_output=True).returncode:
        return None
    return path


def missing_for_edits(folder):
    """What this folder lacks for changes that can be undone: "git" (the program), "repository" (Git turned on in it) or ""."""
    return "git" if not git_program() else "" if (Path(folder) / ".git").exists() else "repository"


def redact(text):
    return FIELDS.sub(r"\1[redacted]", SECRETS.sub("[redacted]", text))


def hidden(name):
    """Files no AI should read: secrets, and generated or heavy ones."""
    return bool(SENSITIVE.search(name) or HEAVY.search(name) or SKIP & set(name.split("/")[:-1]))


def list_files(folder):
    names, git = [], git_program() if (folder / ".git").exists() else None
    if git:
        out = subprocess.run([git, "ls-files", "-z", "-co", "--exclude-standard"], cwd=folder, capture_output=True, timeout=30).stdout
        names = [n for n in out.decode("utf-8", "replace").split("\0") if n]
    if not names:
        for root, folders, files in os.walk(folder):
            folders[:] = sorted(d for d in folders if d not in SKIP and not d.startswith("."))
            names += [(Path(root) / f).relative_to(folder).as_posix() for f in files]
            if len(names) > 5000:
                break
    return sorted((n for n in names if not hidden(n)), key=lambda n: (n.count("/"), n))


def github_name(folder):
    """'owner/name' when the folder comes from GitHub. Only the name leaves this computer: an address can hold a password."""
    git = git_program() if (folder / ".git").exists() else None
    try:
        out = git and subprocess.run([git, "remote", "get-url", "origin"], cwd=folder, capture_output=True, timeout=10).stdout.decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"(?:^|[/@.])github\.com[:/]([A-Za-z0-9-]+/[A-Za-z0-9._-]+?)(?:\.git)?/?\s*$", out or "")
    return m[1] if m else None


def key_words(task):
    return {w[:6] for w in re.findall(r"\w{4,}", task.lower())}


def is_big(folder, limit=100_000):
    """Too big to send whole, so it pays to locate the right files first."""
    total = 0
    for n in list_files(folder):
        try:
            total += min((folder / n).lstat().st_size, 200_000)
        except OSError:
            pass
        if total > limit:
            return True
    return False


def real_places(folder, answer):
    """The files named in a locator's answer that really exist, one line each."""
    known, lines, seen = sorted(list_files(folder), key=len, reverse=True), [], set()
    for line in answer.splitlines()[:15]:
        name = next((n for n in known if n in line), None)
        if name and name not in seen:
            seen.add(name)
            lines.append((name, redact(line.strip(" -*`"))[:200]))
    return lines[:10]


def excerpts(folder, limit, task, edit=False, places=()):
    """For AIs that cannot open files: the project map plus the files that best match the task, with secrets removed.
    An AI that edits needs whole files, and files that share no word with the task, while there is room.
    With `places` (files a locator chose), only those go."""
    words, scored, root = key_words(task), [], folder.resolve()

    def read(n):
        path = folder / n
        try:
            if path.is_symlink() or root not in path.resolve().parents or path.stat().st_size > 200_000:
                return None
            return path.read_text("utf-8")
        except (OSError, UnicodeDecodeError):
            return None

    for n in list(places) or list_files(folder):
        text = read(n)
        if text is not None:  # only the score stays: all the texts together could fill the memory
            low = text.lower()
            scored.append((sum(3 * (w in n.lower()) + (w in low) for w in words) / (1 + len(text) / 20_000), n))
    parts = [project_map(folder, limit // 6, task)]
    room = limit - len(parts[0])
    for score, n in scored if places else sorted(scored, key=lambda x: -x[0]):
        if (score <= 0 and not edit and not places) or room < 500:
            break
        piece = f"\n=== {n} ===\n{redact(read(n) or '')[:min(max(20_000 if edit else 8000, limit // 4), room - 100)]}"
        parts.append(piece)
        room -= len(piece)
    return "\n".join(parts)


def project_map(folder, limit, task=""):
    """A short index (files and main names) so the AI finds things without exploring everything.
    Small projects go in whole and always identical, which helps prompt caching. Large ones keep what matches the task."""
    lines = []
    for n in list_files(folder):
        path, symbols = folder / n, []
        try:
            if path.suffix in CODE and not path.is_symlink() and path.stat().st_size < 200_000:
                symbols = list(dict.fromkeys(SYMBOL.findall(path.read_text("utf-8", "ignore"))))[:8]
        except OSError:
            pass
        lines.append(n + (": " + " ".join(symbols) if symbols else ""))
    if sum(len(line) + 1 for line in lines) <= limit:
        return "\n".join(lines)
    words, chosen, used = key_words(task), set(), 0
    for line in sorted(lines, key=lambda line: -sum(w in line.lower() for w in words)):
        if used + len(line) + 1 > limit:
            break
        chosen.add(line)
        used += len(line) + 1
    return "\n".join([line for line in lines if line in chosen] + [f"({len(lines) - len(chosen)} more files; use Glob)"])


def overview(folder, limit):
    """What an AI needs to write the index of a project without opening it all: every file, its main names and how the project presents itself."""
    known, parts = list_files(folder), []
    for n in known:
        if "/" not in n and re.fullmatch(r"(?i)readme(\.\w+)?|package\.json|pyproject\.toml|go\.mod|cargo\.toml|composer\.json|makefile|agents\.md|claude\.md|gemini\.md", n):
            path = folder / n
            if not path.is_symlink():
                keep = 8000 if n.lower() in ("agents.md", "claude.md", "gemini.md") else 2500
                parts.append(f"\n=== {n} ===\n{redact(path.read_text('utf-8', 'ignore'))[:keep]}")
    said = "\n".join(parts)[:limit // 2]
    return project_map(folder, limit - len(said)) + "\n" + said


def describe(block):
    """What an AI is doing now, from the tool it called."""
    i = block.get("input") or {}
    target = os.path.basename(str(i.get("file_path") or i.get("pattern") or i.get("query") or ""))[:80]
    return redact(f"{block.get('name')} {target}".strip())
