"""Gives each task its own copy of a project, so that several AIs work at once without overwriting each other.
The copy starts from the files as they are, the owner's unsaved work included. Only what the AI changed comes back, all or nothing,
and only if nobody changed the same lines meanwhile. Commits stay loose under refs/skynet: branches, index and stash are not touched."""
import os
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from checks import MAX_DIFF
from project import hidden, redact

KEEP = 30 * 86400  # how long a change can be undone


class Repo:
    def __init__(self, folder):
        self.folder, self.program = folder, shutil.which("git")
        self.dir = self.git("rev-parse", "--absolute-git-dir", env={}).decode().strip()

    def git(self, *args, tree=None, index=None, data=None, env=None):
        """Runs Git with no hooks. Raises OSError when it fails."""
        if env is None:
            env = {"GIT_DIR": self.dir, "GIT_WORK_TREE": str(tree or self.folder), "GIT_LITERAL_PATHSPECS": "1", **({"GIT_INDEX_FILE": str(index)} if index else {})}
        if not self.program:
            raise OSError("Git is not installed")
        try:
            r = subprocess.run([self.program, "-c", "core.hooksPath=" + os.devnull, "-c", "core.fsmonitor=false", "-c", "core.quotepath=false",
                                "-c", "user.name=skynet", "-c", "user.email=skynet@localhost", "-c", "commit.gpgsign=false", *args],
                               cwd=tree or self.folder, input=data, capture_output=True, timeout=120, env={**os.environ, **env})
        except subprocess.SubprocessError as e:
            raise OSError(str(e))
        if r.returncode:
            raise OSError(r.stderr.decode("utf-8", "replace")[:500])
        return r.stdout

    def commit(self, tree, index, parent=None):
        """The files of `tree` as a loose commit. New files that hold secrets or are generated stay out."""
        new = [n for n in self.git("ls-files", "-z", "-o", "--exclude-standard", tree=tree, index=index).decode("utf-8", "surrogateescape").split("\0")
               if n and not n.endswith("/") and not hidden(n)]
        self.git("add", "-u", tree=tree, index=index)
        if new:
            self.git("add", "--pathspec-from-file=-", "--pathspec-file-nul", tree=tree, index=index, data="\0".join(new).encode("utf-8", "surrogateescape"))
        made = self.git("write-tree", tree=tree, index=index).decode().strip()
        return self.git("commit-tree", made, *(["-p", parent] if parent else []), data=b"Skynet").decode().strip()

    def patch(self, old, new):
        return self.git("diff", "--binary", "--full-index", "--no-ext-diff", "--no-textconv", "--no-renames", "--no-color", old, new)

    def apply(self, patch, back=False):
        """All or nothing. False when the same lines changed meanwhile."""
        if not patch:
            return True
        try:
            self.git("apply", "--whitespace=nowarn", *(["-R"] if back else []), data=patch)
            return True
        except OSError:
            return False


class Copy:
    def __init__(self, folder, place):
        """Raises OSError when this project cannot be copied: then only one task at a time may work on it."""
        self.repo, self.place = Repo(folder), Path(place)
        special = folder / ".gitattributes"
        if (folder / ".gitmodules").exists() or (special.exists() and "filter=" in special.read_text("utf-8", "ignore")):
            raise OSError("submodules and large file storage do not fit in a copy")
        self.temp = tempfile.TemporaryDirectory(prefix="skynet-")
        self.index = Path(self.temp.name) / "index"
        try:
            if (Path(self.repo.dir) / "index").exists():
                shutil.copyfile(Path(self.repo.dir) / "index", self.index)
            self.before = self.repo.commit(folder, self.index)
            self.repo.git("read-tree", self.before, tree=folder, index=self.index)
            self.wipe()
            self.place.mkdir(parents=True)
            self.repo.git("checkout-index", "-a", "-u", "-q", tree=self.place, index=self.index)
        except OSError:
            self.close()
            raise

    def wipe(self):
        if self.place.is_symlink():
            raise OSError("not a folder")
        shutil.rmtree(self.place, ignore_errors=True)

    def close(self):
        self.wipe()
        self.temp.cleanup()

    def finish(self):
        """(changed files, readable diff with secrets removed). Keeps what changed in `self.change`."""
        self.after = self.repo.commit(self.place, self.index, self.before)
        self.change = self.repo.patch(self.before, self.after)
        names = [n for n in self.repo.git("diff", "--name-only", "--no-renames", "-z", self.before, self.after).decode("utf-8", "replace").split("\0") if n]
        shown = [n for n in names if not hidden(n)]
        text = redact(self.repo.git("diff", "--no-ext-diff", "--no-textconv", "--no-color", self.before, self.after, "--", *shown).decode("utf-8", "replace")) if shown else ""
        return names, text if len(text) <= MAX_DIFF else text[:MAX_DIFF] + "\n(cut)"

    def old(self, name):
        """The text of a file before the AI changed it, or None."""
        try:
            return self.repo.git("show", f"{self.before}:{name}").decode("utf-8")
        except (OSError, UnicodeDecodeError):
            return None

    def deliver(self):
        return self.repo.apply(self.change)

    def take_back(self):
        return self.repo.apply(self.change, back=True)

    def remember(self, task_id):
        """Keep both versions for a while, so that the change can be undone."""
        number = len(kept(self.repo, task_id))
        for name, commit in (("before", self.before), ("after", self.after)):
            self.repo.git("update-ref", f"refs/skynet/{task_id}/{number}/{name}", commit)
        for line in self.repo.git("for-each-ref", "--format=%(refname) %(committerdate:unix)", "refs/skynet").decode().splitlines():
            ref, _, at = line.partition(" ")
            if at.isdigit() and int(at) < time.time() - KEEP:
                self.repo.git("update-ref", "-d", ref)


def kept(repo, task_id):
    lines = repo.git("for-each-ref", "--format=%(refname) %(objectname)", f"refs/skynet/{int(task_id)}/").decode().split("\n")
    found = {}
    for line in filter(None, lines):
        ref, commit = line.split(" ")
        found.setdefault(int(ref.split("/")[3]), {})[ref.split("/")[4]] = commit
    return [found[n] for n in sorted(found)]


def undo(folder, tasks):
    """Take back what these tasks changed, newest first. All of it or none. Later changes by the owner to the same lines stop it."""
    repo = Repo(folder)
    steps = [repo.patch(k["before"], k["after"]) for i in tasks for k in reversed(kept(repo, i)) if len(k) == 2]
    for n, step in enumerate(steps):
        if not repo.apply(step, back=True):
            for done in reversed(steps[:n]):
                repo.apply(done)
            return False
    for i in tasks:
        for line in repo.git("for-each-ref", "--format=%(refname)", f"refs/skynet/{int(i)}/").decode().splitlines():
            repo.git("update-ref", "-d", line)
    return bool(steps)
