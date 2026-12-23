"""GitHub: each person's access, the repositories, and the work done straight on them without any computer.

The server acts as one more "computer", HERE: it reads a repository for the AIs that cannot open files and delivers their edits
as a pull request. An AI of a plan gets the same text on whatever computer runs it. What was checked is then merged (extras.py). Each person has one access, encrypted in their own database.
"""
import json
import re
import secrets
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path
from urllib.parse import quote, urlsplit

from core import Gone, Refused, lock, one, sql  # first: it finds the files shared with computer/
from checks import broken
from edits import Rejected, read_edits
from project import excerpts, is_big, overview, project_map, real_places, redact
from providers import NoRedirect
from readiness import measure, read
from rules import broken_rules

CAN = ["measure", "rules"]
HERE = "GitHub (server)"  # the parentheses keep any real computer from having this name
API = "https://api.github.com"
FILES = "codeload.github.com"
ADDRESS = re.compile(r"(?:https://github\.com/|git@github\.com:)?([A-Za-z0-9-]{1,39}/[A-Za-z0-9._-]{1,100}?)(?:\.git)?/?")
NEW_TOKEN = ("https://github.com/settings/personal-access-tokens/new?name=Skynet&description=Skynet+reads+your+projects+and+opens+pull+requests"
             "&expires_in=366&contents=write&pull_requests=write")
MAX_DOWNLOAD = 100_000_000
MAX_FILES = 20_000
MAX_SIZE = 400_000_000
EXCERPTS, WHOLE = 24_000, 80_000  # an AI of a plan pays nothing per token, and has no other way to see the files


def name_of(address):
    """'owner/name' from an address, or None."""
    m = ADDRESS.fullmatch(address.strip()) if isinstance(address, str) else None
    return m[1] if m and m[1].split("/")[1] not in (".", "..") else None


def access():
    """The key of the person whose database is open."""
    row = one("SELECT token FROM github")
    return row and row["token"]


def call(token, path, body=None, method=None):
    """One request to the API. Errors never carry the token or GitHub's own text."""
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "skynet/1.0",
               **({"Authorization": "Bearer " + token} if token else {})}
    r = urllib.request.Request(API + path, body and json.dumps(body).encode(), headers, method=method)
    try:
        with urllib.request.build_opener(NoRedirect).open(r, timeout=30) as answer:
            return json.loads(answer.read(20_000_000) or b"null")
    except urllib.error.HTTPError as e:
        e.close()
        goes_to = e.headers.get("Location", "")
        if e.code in (301, 302, 307, 308) and not body:
            # a renamed repository moves inside the API; anything else, such as the files, is up to the caller
            return call(token, goes_to[len(API):]) if goes_to.startswith(API + "/") else goes_to
        if e.code == 401:
            raise Refused("github_key", "GitHub refused the access key: it is wrong or expired. Connect GitHub again.")
        if e.code == 429 or (e.code == 403 and e.headers.get("x-ratelimit-remaining") == "0"):
            raise Refused("github_limit", "GitHub's request limit was reached. Try again in an hour" + ("." if token else ", or connect GitHub."))
        if e.code in (403, 404):
            raise Refused("github_unseen", "GitHub did not show this repository, or the access key does not allow this. Check the address and the key.")
        raise Refused("github_silent", f"GitHub answered with error {e.code}.")
    except (OSError, ValueError):
        raise Refused("github_silent", "GitHub did not answer.")


def connect(token):
    if not isinstance(token, str) or not re.fullmatch(r"[A-Za-z0-9_]{20,255}", token.strip()):
        raise Refused("github_key", "That does not look like a GitHub access key.")
    login = call(token.strip(), "/user")["login"]
    with lock:
        sql("DELETE FROM github")
        sql("INSERT INTO github VALUES(?,?)", login, token.strip())
    for p in sql("SELECT * FROM projects"):  # a new key may open more, or less
        if name_of(p["repo"]):
            try:
                sql("UPDATE projects SET push=? WHERE id=?", int(look(p["repo"])["push"]), p["id"])
            except Refused:
                sql("UPDATE projects SET push=0 WHERE id=?", p["id"])
    announce()
    return login


def disconnect():
    """GitHub itself still accepts the key until the person deletes it there."""
    sql("DELETE FROM github")
    sql("UPDATE projects SET push=0")
    announce()


def about(r):
    return {"name": r["full_name"], "private": bool(r.get("private")), "push": bool((r.get("permissions") or {}).get("push"))}


def look(address):
    """A repository this person can use. Public ones need no access, but then are read-only."""
    name = name_of(address)
    if not name:
        raise Refused("needs_repo", "Give a GitHub repository, such as https://github.com/owner/name.")
    try:
        return about(call(access(), "/repos/" + name))
    except Refused as e:
        if e.code == "github_unseen" and not access():
            raise Refused("github_connect", "GitHub did not show this repository. If it is private, connect GitHub first: New project, set the name and the repository yourself.")
        raise


def repositories():
    row = one("SELECT * FROM github")
    found = []
    for page in range(1, 6 if row else 1):
        part = call(row["token"], f"/user/repos?sort=pushed&per_page=100&page={page}")
        found += map(about, part)
        if len(part) < 100:
            break
    return {"login": row and row["login"], "new_token": NEW_TOKEN, "repositories": found}


def offered():
    """The GitHub projects, as a computer would list its folders."""
    out = {}
    for p in sql("SELECT repo, push FROM projects"):
        name = name_of(p["repo"])
        if name:
            out[name.lower()] = out.get(name.lower(), False) or bool(p["push"])
    return [{"name": n, "edit": push, "share": True, "patch": push} for n, push in sorted(out.items())]


def announce():
    """Make a new project usable at once, without waiting for the next round."""
    sql("INSERT INTO computers(name,projects,vias,beat,can) VALUES(?,?,'[]',?,?) ON CONFLICT(name) DO UPDATE SET projects=excluded.projects, beat=excluded.beat",
        HERE, json.dumps(offered()), time.time(), " ".join(CAN))


def work():
    """One step on a repository: choose excerpts or deliver edits. True when there was something to do."""
    import optimize
    from workers import next_task, report  # workers imports this file
    projects = offered()
    if not projects and not one("SELECT 1 FROM computers WHERE name=?", HERE):
        return False
    t = next_task(HERE, projects, [], 1, CAN)
    if not t:
        return False
    if t["via"] == "chore":
        optimize.received(t["id"], look_over(t))
        return True
    problems = ""
    try:
        status, text = do(t)
    except Rejected as e:  # the AI can write these edits again
        status, text = "failed", f"No file was changed: {e}."
        problems = text
    except Refused as e:
        status, text = "failed", str(e)
    except Gone:  # the account was removed meanwhile
        raise
    except Exception as e:
        print(f"github: {type(e).__name__}", file=sys.stderr, flush=True)
        status, text = "failed", "The repository could not be read or changed. Try again."
    report(HERE, t["id"], status, text, problems=problems)
    return True


def look_over(t):
    """Measure a repository. Its tests cannot run here, so an optimization only writes the index."""
    try:
        project = next(p for p in sql("SELECT * FROM projects") if (name_of(p["repo"]) or "").lower() == t["project"])
        with tempfile.TemporaryDirectory(prefix="skynet-") as temp:
            folder, token, name = Path(temp) / "files", access(), name_of(project["repo"])
            download(token, name, beginning(token, name, project)["sha"], folder, lambda: None)
            return dict(measure(read(folder)), edit=bool(project["push"]))
    except Exception as e:
        return {"error": type(e).__name__}


def do(t):
    from workers import heartbeat, locate
    task = one("SELECT * FROM tasks WHERE id=?", t["id"])
    project = one("SELECT * FROM projects WHERE id=?", task["project_id"]) if task["project_id"] else None
    if not project or (name_of(project["repo"]) or "").lower() != t["project"]:
        raise Refused("no_project", "The project of this task no longer uses this repository.")
    token, name = access(), name_of(project["repo"])
    with tempfile.TemporaryDirectory(prefix="skynet-") as temp:
        folder = Path(temp) / "files"
        start = beginning(token, name, project)
        modes, left_out = download(token, name, start["sha"], folder, lambda: heartbeat(HERE, t["id"], "GitHub"))
        if t.get("gather") and (t["rules"] or {}).get("index"):
            return "gathered", overview(folder, EXCERPTS)
        if t.get("gather"):
            places = []
            if (t["locator"] or {}).get("via") == "api" and is_big(folder):
                places = real_places(folder, locate(HERE, t["id"], project_map(folder, 12_000, t["words"])))
            whole = t["via"] != "api"
            return "gathered", excerpts(folder, WHOLE if whole else EXCERPTS, t["words"], t["edit"] or whole, [name for name, _ in places])
        if t["via"] != "apply":
            raise Refused("bad_request", "Only a computer can do this.")
        if not project["push"]:
            raise Refused("read_only", "Skynet can only read this repository.")
        said, files, before = read_edits(folder, t["prompt"])
        for path, content in files.items():
            name_here = path.relative_to(folder).as_posix()
            wrong = name_here.endswith((".py", ".json")) and broken(name_here, content)
            if wrong and not (path in before and broken(name_here, before[path].decode("utf-8"))):
                raise Rejected(f"{name_here} would be broken, {wrong}")
        if t["rules"]:
            for path, content in files.items():
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, "utf-8")
            changed = [path.relative_to(folder).as_posix() for path in files]
            wrong = broken_rules(t["rules"], changed, lambda n: before[folder / n].decode("utf-8") if folder / n in before else None, folder)
            if wrong:
                raise Rejected(wrong)
        files = {path.relative_to(folder).as_posix(): content for path, content in files.items()}
        if left_out & set(files):
            raise Rejected("a file is too large or is a link")
        address, sha = deliver(token, name, project, start, files, modes, redact(said))
        from extras import note  # extras imports this file
        note(project["id"], start, sha, bool(t["rules"]) or task["verify"] in ("ok", "fixed"), bool(task["criteria"]))
    return "done", redact(said) + ("\n\n" if said else "") + "Files changed: " + ", ".join(files) + f"\nPull request: {address}"


def beginning(token, name, project):
    """Where to work from: the open pull request of this project, so that each task sees the one before, or the main branch."""
    if project["pull"]:
        p = call(token, f"/repos/{name}/pulls/{project['pull']}")
        if p.get("state") == "open" and p["head"]["ref"].startswith("skynet/"):
            return {"sha": p["head"]["sha"], "branch": p["head"]["ref"], "url": p["html_url"]}
    main = call(token, "/repos/" + name)["default_branch"]
    return {"sha": call(token, f"/repos/{name}/commits/{quote(main, safe='')}")["sha"], "branch": None, "main": main}


def open_files(address):
    """This address carries its own short permission, so the key is not sent there."""
    if not isinstance(address, str) or urlsplit(address).scheme != "https" or urlsplit(address).hostname != FILES:
        raise Refused("github_silent", "GitHub did not deliver the files.")
    return urllib.request.build_opener(NoRedirect).open(urllib.request.Request(address, headers={"User-Agent": "skynet/1.0"}), timeout=60)


def download(token, name, sha, folder, beat):
    """Unpack one version of the repository. Returns the executable files and the names left out (links and huge files)."""
    address = call(token, f"/repos/{name}/tarball/{sha}")
    modes, left_out, count, total = set(), set(), 0, 0
    folder.mkdir()
    with tempfile.TemporaryFile() as packed:
        try:
            with open_files(address) as r:
                size, last = 0, 0
                while part := r.read(1 << 20):
                    size += len(part)
                    if size > MAX_DOWNLOAD:
                        raise Refused("too_long", "This repository is too large to work on without a computer. Connect its folder on a computer.")
                    packed.write(part)
                    if time.monotonic() - last > 20:
                        last = time.monotonic()
                        beat()
        except (OSError, ValueError):
            raise Refused("github_silent", "GitHub did not deliver the files.")
        packed.seek(0)
        with tarfile.open(fileobj=packed, mode="r:gz") as tar:
            for m in tar:
                tar.members = []  # tarfile would keep a record of every file
                parts = m.name.split("/")[1:]
                if not parts or m.isdir():
                    continue
                if any(p in ("", ".", "..") or "\\" in p or "\0" in p for p in parts):
                    continue
                inside = "/".join(parts)
                if not m.isfile() or m.size > 5_000_000:
                    left_out.add(inside)
                    continue
                count, total = count + 1, total + m.size
                if count > MAX_FILES or total > MAX_SIZE:
                    raise Refused("too_long", "This repository is too large to work on without a computer. Connect its folder on a computer.")
                path = folder.joinpath(*parts)  # links are never created, so nothing can lead outside
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(tar.extractfile(m).read())
                if m.mode & 0o100:
                    modes.add(inside)
    return modes, left_out


def deliver(token, name, project, start, files, modes, said):
    """Commit to the project's own branch and return (the address of its pull request, the commit)."""
    base = f"/repos/{name}"
    title = "Skynet: " + ", ".join(sorted(files))[:120]
    tree = call(token, f"{base}/git/trees", {"base_tree": call(token, f"{base}/git/commits/{start['sha']}")["tree"]["sha"], "tree": [
        {"path": p, "mode": "100755" if p in modes else "100644", "type": "blob", "content": text} for p, text in files.items()]})["sha"]
    commit = call(token, f"{base}/git/commits", {"message": title, "tree": tree, "parents": [start["sha"]]})["sha"]
    if start["branch"]:
        call(token, f"{base}/git/refs/heads/{start['branch']}", {"sha": commit, "force": False}, "PATCH")
        return start["url"], commit
    branch = "skynet/" + secrets.token_hex(4)
    call(token, f"{base}/git/refs", {"ref": "refs/heads/" + branch, "sha": commit})
    try:
        pull = call(token, f"{base}/pulls", {"title": title, "head": branch, "base": start["main"], "body": said or title})
    except Refused:  # the key may write files but not open pull requests: the work is on the branch all the same
        return f"https://github.com/{name}/compare/{branch}?expand=1", commit
    with lock:
        sql("UPDATE projects SET pull=? WHERE id=?", pull["number"], project["id"])
    return pull["html_url"], commit
