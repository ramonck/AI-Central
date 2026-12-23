"""What the computers call: next task, heartbeat, report."""
import json
import time

import github
from core import Refused, VALID_NAME, lock, one, sql
from costs import record_usage
from orchestrator import model_for, reassess
from talk import CENTRAL, say
from tasks import finish, full_prompt, housekeeping

def next_task(pc, projects, vias):
    """Record that a computer is alive and hand it the next task it can do.
    A folder that comes from GitHub also answers for its repository, whatever the folder is called there."""
    known, folders = [], {}
    for p in projects[:200] if isinstance(projects, list) else []:
        if isinstance(p, dict):
            known.append(p)
            repo = github.name_of(p.get("github"))
            if repo and pc != github.HERE:
                folders[repo.lower()] = p.get("name")
                known.append(dict(p, name=repo.lower()))
    t = pick_task(pc, known, vias)
    return t and dict(t, project=folders.get(t["project"], t["project"]))


def pick_task(pc, projects, vias):
    housekeeping()
    vias = [v for v in ("claude", "codex") if isinstance(vias, list) and v in vias]
    clean = [{"name": p["name"], "edit": p.get("edit") is True, "share": p.get("share") is True,
              "patch": p.get("patch") is True} for p in projects
             if VALID_NAME.match(str(p.get("name", ""))) or github.name_of(p.get("name"))]
    allowed, shared = {p["name"]: p["edit"] for p in clean}, {p["name"] for p in clean if p["share"]}
    patchable = {p["name"] for p in clean if p["edit"] and p["share"] and p["patch"]}  # may receive edits written by other AIs
    with lock:
        sql("INSERT INTO computers VALUES(?,?,?,?) ON CONFLICT(name) DO UPDATE SET projects=excluded.projects, vias=excluded.vias, "
            "beat=excluded.beat", pc, json.dumps(clean), json.dumps(vias), time.time())
        reassess()
        for t in sql("SELECT * FROM tasks WHERE status='queued' ORDER BY id"):
            if t["stage"] == "apply":  # an API AI wrote the edits; the computer that has the files checks and saves them
                if t["project"] in patchable and t["computer"] in (None, pc):
                    sql("UPDATE tasks SET status='running', executor=?, started=?, beat=?, action='', live=0 WHERE id=?", pc, time.time(), time.time(), t["id"])
                    return {"id": t["id"], "via": "apply", "project": t["project"], "prompt": t["patch"], "edit": True, "level": t["level"]}
                continue
            reviewing = t["stage"] == "review"
            name = t["reviewer"] if reviewing else t["ai"]
            ai = one("SELECT * FROM ais WHERE name=? AND enabled=1 AND paused_until<?", name, time.time())
            project = None if reviewing else t["project"]
            # an API AI works on the server, but a computer must first pick the project excerpts
            gather = bool(ai and ai["via"] == "api" and project and t["files"] is None)
            if not ai or (ai["via"] not in vias and not gather):
                continue
            if project and ai["via"] != "claude" and project not in (patchable if t["edit"] else shared):
                continue
            if project and (project not in allowed or (t["edit"] and not allowed[project]) or t["computer"] not in (None, pc)):
                continue
            now, level = time.time(), "medium" if reviewing else t["level"]
            sql("UPDATE tasks SET status='running', executor=?, started=?, beat=?, action='', live=0 WHERE id=?", pc, now, now, t["id"])
            return {"id": t["id"], "via": ai["via"], "gather": gather, "project": project, "prompt": full_prompt(t), "words": t["prompt"], "edit": bool(t["edit"]) and not reviewing,
                    "level": level, "model": model_for(name, level), "web": not project and not reviewing and t["kind"] == "research"}
    return None


def heartbeat(pc, task_id, action, tokens=0):
    with lock:
        sql("UPDATE computers SET beat=? WHERE name=?", time.time(), pc)
        t = one("SELECT * FROM tasks WHERE id=? AND executor=? AND status='running'", task_id, pc)
        if not t:
            return True
        sql("UPDATE tasks SET beat=?, action=?, live=? WHERE id=?", time.time(), str(action or "")[:200], whole(tokens), task_id)
        return bool(t["cancel"])


def whole(n):
    return n if type(n) is int and 0 <= n < 10**12 else 0


def report(pc, task_id, status, result="", tokens=0, resets=None):
    """Besides the normal endings: 'escalate' (needs a stronger model), 'gathered' (project excerpts) and 'no_quota' (subscription limit reached)."""
    if status not in ("done", "failed", "cancelled", "escalate", "gathered", "no_quota"):
        raise Refused("bad_request", "Invalid status.")
    with lock:
        t = one("SELECT * FROM tasks WHERE id=? AND executor=? AND status='running'", task_id, pc)
        if not t:
            return
        tokens, ai = whole(tokens), t["reviewer"] if t["stage"] == "review" else t["ai"]
        sql("UPDATE tasks SET tokens=tokens+?, live=0 WHERE id=?", tokens, task_id)
        if status != "gathered" and t["stage"] != "apply":
            record_usage(ai, tokens, 0)
        if status == "gathered":
            if t["cancel"]:
                return finish(task_id, "cancelled", "")
            # edits must go back to the computer whose files the AI saw
            sql("UPDATE tasks SET status='queued', computer=CASE WHEN edit THEN executor ELSE computer END, executor=NULL, action=NULL, files=? "
                "WHERE id=?", str(result)[:40_000], task_id)
            say(task_id, CENTRAL, ai, "files", pc)
            return None
        if status != "no_quota":
            return finish(task_id, status, str(result), *(() if t["stage"] == "apply" else (tokens, 0)))
        now = time.time()
        resets = resets if isinstance(resets, (int, float)) and now < resets < now + 8 * 86400 else now + 3600
        sql("UPDATE ais SET paused_until=? WHERE name=?", resets, ai)
        if t["cancel"]:
            return finish(task_id, "cancelled", "")
        say(task_id, ai, CENTRAL, "quota", tokens=tokens, cost=0)
        sql("UPDATE tasks SET status='queued', executor=NULL, action=NULL WHERE id=?", task_id)
        reassess()
