"""The repositories of a project. One saves the changes (projects.repo); the others are optional and only read: the server takes what matters
of them to every AI, as text. What a creation makes goes back to the first one too, and what was checked is merged there, so that the next request starts from it."""
import json
import re
import tempfile
import time
from pathlib import Path

import github
import history
import projects
from core import Refused, lock, one, sql
from project import excerpts
from quality import close
from stages import PAGES

MOST = 5
# seconds after the last change: nothing is merged before FIRST; without a sign of tests, not before QUIET, because they may start late; after LAST, a person is needed
FIRST, QUIET, LAST = 60, 600, 3600
FREE, PAID = 40_000, 16_000  # characters for all of them together: an AI of a plan pays nothing per token


def change(project_id, add=None, remove=None):
    """The owner's buttons."""
    row = projects.by_id(project_id)
    name = github.look(add)["name"] if add else None  # before the lock: GitHub may take long
    with lock:
        row = projects.by_id(project_id)
        more = projects.others(row)
        if name and name.lower() == (github.name_of(row["repo"]) or "").lower():
            raise Refused("repo_same", "This is already the project's own repository.")
        if name and name not in more:
            if len(more) >= MOST:
                raise Refused("repos_full", f"A project takes up to {MOST} other repositories.")
            more.append(name)
        sql("UPDATE projects SET more=? WHERE id=?", json.dumps([n for n in more if n != remove]), project_id)


def save_in(project_id, name):
    """From now on, changes go to this one of its repositories. The one before stays, only to read."""
    row = projects.by_id(project_id)
    if name not in projects.others(row) or (row["repo"] and not github.name_of(row["repo"])):  # a connected folder stays where its files are
        raise Refused("bad_request", "Choose one of the other repositories of this project.")
    if not github.look(name)["push"]:
        raise Refused("repo_no_push", "Skynet can only read this repository. Give the GitHub key permission to write in it.")
    with lock:
        projects.save(project_id, name, row["context"] or "")
        if row["repo"]:
            change(project_id, github.name_of(row["repo"]))


def read(name, words, limit, fill):
    """What matters of one repository. Each file is named after it, so that nobody takes it for a file of the project."""
    with tempfile.TemporaryDirectory(prefix="skynet-") as temp:
        folder, token = Path(temp) / "files", github.access()
        github.download(token, name, github.beginning(token, name, {"pull": None})["sha"], folder, lambda: None)
        return re.sub(r"^=== (.+) ===$", lambda m: f"=== {name}: {m[1]} ===", excerpts(folder, limit, words, fill), flags=re.M)


def gather():
    """Bring the repositories of the oldest task that waits for them. Without them it fails and says why, instead of guessing. True when there was one."""
    t = one("SELECT * FROM tasks WHERE status='queued' AND fetch=1 ORDER BY id LIMIT 1")
    if not t:
        return False
    project = one("SELECT * FROM projects WHERE id=?", t["project_id"])
    names, parts, wrong = projects.others(project) if project else [], [], None
    free = one("SELECT 1 FROM ais WHERE name=? AND via!='api'", t["ai"])
    for name in names:
        try:
            parts.append(f"## {name}\n" + read(name, t["prompt"], (FREE if free else PAID) // len(names), bool(free)))
        except Refused as e:
            wrong = f"{name}: {e}"
        except Exception as e:
            wrong = f"{name}: the repository could not be read ({type(e).__name__})."
        if wrong:
            break
    with lock:  # it may have been cancelled meanwhile
        if one("SELECT 1 FROM tasks WHERE id=? AND status='queued'", t["id"]):
            if wrong:
                close(t, "failed", wrong)
            else:
                sql("UPDATE tasks SET fetch=0, refs=? WHERE id=?", "\n\n".join(parts) or None, t["id"])
    return True


def note(project_id, start, sha, checked, whole=False):
    """Changes went to the pull request. projects.due: [commit to merge or null, when, when last asked, does it have parts that nobody checked?]
    The parts of a divided request are only checked by its last task, which looks at the `whole`: nothing is merged before that one."""
    before = json.loads(projects.by_id(project_id)["due"] or "null") if start["branch"] else None
    loose = not checked or bool(before and before[3] and not whole)
    sql("UPDATE projects SET due=? WHERE id=?", json.dumps([None if loose else sha, time.time(), 0, loose]), project_id)


def merge():
    """Merge the pull requests whose changes were checked, when GitHub says that nothing is in the way. True when one was merged."""
    now = time.time()
    for p in sql("SELECT * FROM projects WHERE due IS NOT NULL AND push=1"):
        sha, at, asked, _ = json.loads(p["due"])
        if not sha or now - at < FIRST or now - asked < max(20, (now - at) / 20) or one(
                "SELECT 1 FROM tasks WHERE project_id=? AND edit=1 AND status IN ('queued','running')", p["id"]):
            continue
        sql("UPDATE projects SET due=? WHERE id=?", json.dumps([sha, at, now, False]), p["id"])
        token, name, address, wrong, done = github.access(), github.name_of(p["repo"]), "", "", False
        try:
            pull = github.call(token, f"/repos/{name}/pulls/{p['pull']}") if p["pull"] else {}
            address, state = pull.get("html_url", ""), pull.get("mergeable_state")
            if pull.get("state") != "open" or pull["head"]["sha"] != sha:  # the owner already decided, or added something
                sql("UPDATE projects SET due=NULL WHERE id=?", p["id"])
                continue
            ran = tests(token, name, sha) if state in ("clean", "has_hooks", "unstable") else None
            if state in ("clean", "has_hooks") and (ran == "passed" or ran is None and now - at >= QUIET):
                done = join(token, name, p["pull"], sha)
                wrong = "" if done else "GitHub did not accept the merge."
            elif state == "dirty":
                wrong = "It conflicts with newer changes in the main branch."
            elif now - at > LAST or ran == "failed":
                wrong = "The repository's own tests did not pass, or it asks for a review."
        except Refused as e:
            wrong = str(e) if now - at > LAST else ""
        if done or wrong:
            with lock:
                sql("UPDATE projects SET due=NULL WHERE id=?", p["id"])
                history.remember(p["id"], "answer" if done else "failure", "Skynet", (
                    "Merged into the main branch" if done else f"Not merged. {wrong} The changes are in the pull request") + f": {address}")
        if done:
            try:  # the branch has nothing more to say
                github.call(token, f"/repos/{name}/git/refs/heads/{pull['head']['ref']}", method="DELETE")
            except Refused:
                pass
            return True
    return False


def tests(token, name, sha):
    """How the repository's own tests stand for this commit: failed, running, passed, or None when there is no sign of any."""
    def read(path):
        try:
            return github.call(token, f"/repos/{name}/{path}")
        except Refused as e:
            if e.code != "github_unseen":
                raise
            return {}  # the key may not show them
    runs, others = read(f"actions/runs?head_sha={sha}&per_page=100").get("workflow_runs", []), read(f"commits/{sha}/status")
    ends, state = {r["conclusion"] for r in runs}, others.get("state") if others.get("total_count") else None  # GitHub says "pending" when there are none
    if any(r["status"] != "completed" for r in runs) or state == "pending" or "action_required" in ends:
        return "running"
    if state in ("failure", "error") or ends & {"failure", "timed_out", "startup_failure"}:
        return "failed"
    return "passed" if state == "success" or "success" in ends else None


def join(token, name, number, sha):
    """One commit when the repository allows it. `sha`: only exactly what was checked."""
    for method in ("squash", "merge", "rebase"):
        try:
            return bool(github.call(token, f"/repos/{name}/pulls/{number}/merge", {"sha": sha, "merge_method": method}, "PUT").get("merged"))
        except Refused as e:
            if e.code != "github_silent":
                raise
    return False


def keep():
    """Take the newest finished document or page of a creation to the project's repository, in the same pull request as its other changes.
    Only when that repository is private: nobody asked for this text to be published. True when there was one."""
    c = one("SELECT c.* FROM creations c JOIN projects p ON p.id=c.project_id WHERE p.push=1 AND c.status IN ('done','doubt') AND c.finished>COALESCE(c.kept,0) "
            f"AND c.finished>? AND c.type IN ({','.join('?' * (len(PAGES) + 1))}) ORDER BY c.id LIMIT 1", time.time() - 3600, "document", *sorted(PAGES))
    if not c:
        return False
    sql("UPDATE creations SET kept=? WHERE id=?", c["finished"], c["id"])
    project = projects.by_id(c["project_id"])
    name = github.name_of(project["repo"])
    try:
        if name and c["result"] and github.look(name)["private"]:
            token, title = github.access(), re.sub(r"[^\w]+", "-", c["title"] or "").strip("-").lower()[:50]
            path = f"docs/skynet/{c['id']}-{title or 'result'}." + ("html" if c["type"] in PAGES else "md")
            start = github.beginning(token, name, project)
            address, sha = github.deliver(token, name, project, start, {path: c["result"]}, set(), "")
            if c["status"] == "done":  # with open points, it waits in the pull request for the next change that is checked
                note(project["id"], start, sha, True)
            history.remember(project["id"], "answer", "Skynet", f"Saved in the repository: {path}\n{address}")
    except Refused as e:
        history.remember(project["id"], "failure", "", f"The result was not saved in the repository. {e}")
    return True


def work():
    """In one loop, because both write to the same branch."""
    return github.work() or keep() or merge()


ACTIONS = {
    "/api/project/save-in": lambda d: save_in(d.get("id"), d.get("name")),
    "/api/project/rename": lambda d: projects.rename(d.get("id"), d.get("name")),
    "/api/project/repos": lambda d: change(d.get("id"), d.get("add"), d.get("remove")),
}
