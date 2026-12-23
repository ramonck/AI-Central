"""A project shared with other people of this server. Off until its owner shares it, with one person at a time.

A guest sees the project's name, repository address, context, spec and history. With 'ask' they also send requests, which run in the
guest's own database, on the guest's own AIs, computers and cap; only the request and its answer go back to the project's history.
Nothing here opens the owner's keys, computers, tasks, costs or GitHub access.
"""
import re

import attachments
import history
import people
import projects
from core import Refused, acting, is_open, lock, one, person, sql
from orchestrator import explain
from people import rows
from tasks import create_task

ROLES = ("see", "ask")
SEEN = ("id", "kind", "author", "text", "created", "more")  # what a guest gets of each history entry


def share(project_id, name, role="see"):
    projects.by_id(project_id)  # only the owner has it in their database
    p = people.by_name(name)
    if role not in ROLES:
        raise Refused("bad_request", "Use see or ask.")
    if not p or p["id"] == person():
        raise Refused("no_person", "Nobody else here has that name. Check how the person signs in.")
    rows("INSERT INTO shares(owner,project,guest,role) VALUES(?,?,?,?) ON CONFLICT(owner,project,guest) DO UPDATE SET role=excluded.role",
         person(), project_id, p["id"], role)


def unshare(project_id, guest):
    rows("DELETE FROM shares WHERE owner=? AND project=? AND guest=?", person(), project_id, guest)


def leave(share_id):
    rows("DELETE FROM shares WHERE id=? AND guest=?", share_id if type(share_id) is int else 0, person())


def guests(project_id):
    return [dict(g) for g in rows("SELECT p.id, p.name, s.role FROM shares s JOIN people p ON p.id=s.guest WHERE s.owner=? AND s.project=? ORDER BY p.key",
                                  person(), project_id)]


def opened(share_id, role=None):
    """(share, project), read now from the owner's database, or a refusal that is the same for what does not exist."""
    found = rows("SELECT s.*, p.name owner_name FROM shares s JOIN people p ON p.id=s.owner WHERE s.id=? AND s.guest=?",
                 share_id if type(share_id) is int else 0, person())
    s = found[0] if found else None
    if s and is_open(s["owner"]):
        with acting(s["owner"]):
            project = one("SELECT * FROM projects WHERE id=?", s["project"])
        if project:
            if role == "ask" and s["role"] != "ask":
                raise Refused("only_see", "This project was shared with you only to see.")
            return s, project
    raise Refused("no_project", "Project not found.")


def mine():
    """The projects others shared with this person."""
    out = []
    for s in rows("SELECT id FROM shares WHERE guest=? ORDER BY id", person()):
        try:
            s, p = opened(s["id"])
        except Refused:  # deleted by the owner
            continue
        with acting(s["owner"]):
            h = one("SELECT COUNT(*) n, MAX(created) last FROM history WHERE project_id=?", p["id"])
        out.append({"id": s["id"], "name": p["name"], "owner": s["owner_name"], "role": s["role"], "entries": h["n"], "last": h["last"] or p["created"],
                    "version": p["version"]})
    return out


def view(share_id, before=None):
    s, p = opened(share_id)
    with acting(s["owner"]):
        entries = [{k: h[k] for k in SEEN} for h in history.timeline(p["id"], before)]
    return {"history": entries} if before else {"name": p["name"], "owner": s["owner_name"], "role": s["role"], "repo": p["repo"], "context": p["context"],
                                                "spec": p["spec"], "version": p["version"], "history": entries}


def entry(share_id, entry_id):
    s, p = opened(share_id)
    with acting(s["owner"]):
        h = history.entry(entry_id)
    if h["project_id"] != p["id"]:
        raise Refused("not_found", "not found")
    return {"text": h["text"]}


def ask(share_id, prompt, **options):
    """A request of a guest: the project's context goes to a task of their own."""
    s, p = opened(share_id, "ask")
    if not isinstance(prompt, str):
        raise Refused("no_prompt", "Describe the task.")
    with acting(s["owner"]):
        context = projects.context_for(p, prompt)
    with lock:  # nothing starts the task before it has its context
        task_id, plan = create_task(prompt, origin="shared", **options)
        earlier = one("SELECT context FROM tasks WHERE id=?", task_id)["context"]  # when it goes on from another request
        sql("UPDATE tasks SET shared=?, context=? WHERE id=?", s["id"], context + (earlier or "Request:\n"), task_id)
    return plan


def deliver():
    """Called by the engine: finished requests of this person go to the history of the project they were for, if it is still shared."""
    for t in sql("SELECT * FROM tasks WHERE shared IS NOT NULL AND delivered=0 AND finished IS NOT NULL ORDER BY id"):
        with lock:
            sql("UPDATE tasks SET delivered=1 WHERE id=?", t["id"])
            try:
                s, p = opened(t["shared"], "ask")
            except Refused:
                continue
            if t["status"] != "done":
                continue
            name, files = people.current()["name"], attachments.names(attachments.of("task", t["id"]))  # only the names leave the guest's side
            with acting(s["owner"]):
                asked = history.remember(p["id"], "request", name, t["prompt"] + files)
                sql("UPDATE history SET task_id=? WHERE id IN (?,?)", -asked, asked, history.remember(p["id"], "answer", t["ai"], t["result"]))


def read(path):
    """/api/shared/ID, /api/shared/ID?before=ENTRY or /api/shared/ID/ENTRY"""
    m = re.fullmatch(r"/api/shared/(\d{1,12})(?:/(\d{1,12})|\?before=(\d{1,12}))?", path)
    if not m:
        raise Refused("not_found", "not found")
    return entry(int(m[1]), int(m[2])) if m[2] else view(int(m[1]), int(m[3] or 0))


def asked(d):
    options = {k: d[k] for k in ("kind", "level", "ai", "review", "urgent", "parent", "attached") if d.get(k) not in (None, "")}
    return dict(explain(ask(d.get("id"), d.get("prompt"), **options)), made="task")  # nothing of the owner's can be picked


ACTIONS = {
    "/api/shared/ask": asked,
    "/api/share": lambda d: share(d.get("id"), d.get("name"), d.get("role", "see")),
    "/api/share/remove": lambda d: unshare(d.get("id"), d.get("person")),
    "/api/shared/leave": lambda d: leave(d.get("id")),
}
