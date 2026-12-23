"""What the computers call: next task, heartbeat, report."""
import json
import time

from core import Refused, VALID_NAME, lock, one, sql
from api import ask_api
from orchestrator import check_level, locator, model_for, reassess
from tasks import finish, full_prompt, housekeeping

def next_task(pc, projects, vias):
    """Record that a computer is alive and hand it the next task it can do."""
    housekeeping()
    vias = [v for v in ("claude", "codex") if isinstance(vias, list) and v in vias]
    clean = [{"name": p["name"], "edit": p.get("edit") is True, "share": p.get("share") is True,
              "patch": p.get("patch") is True} for p in (projects[:200] if isinstance(projects, list) else [])
             if isinstance(p, dict) and VALID_NAME.match(str(p.get("name", "")))]
    allowed, shared = {p["name"]: p["edit"] for p in clean}, {p["name"] for p in clean if p["share"]}
    patchable = {p["name"] for p in clean if p["edit"] and p["share"] and p["patch"]}  # may receive edits written by other AIs
    with lock:
        sql("INSERT INTO computers VALUES(?,?,?,?) ON CONFLICT(name) DO UPDATE SET projects=excluded.projects, vias=excluded.vias, "
            "beat=excluded.beat", pc, json.dumps(clean), json.dumps(vias), time.time())
        reassess()
        for t in sql("SELECT * FROM tasks WHERE status='queued' ORDER BY id"):
            if t["stage"] == "apply":  # an API AI wrote the edits; the computer that has the files checks and saves them
                if t["project"] in patchable and t["computer"] in (None, pc):
                    sql("UPDATE tasks SET status='running', executor=?, beat=?, action='' WHERE id=?", pc, time.time(), t["id"])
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
            now, level = time.time(), check_level(t) if reviewing else t["level"]
            sql("UPDATE tasks SET status='running', executor=?, started=?, beat=?, action='' WHERE id=?", pc, now, now, t["id"])
            finder = locator(t) if project and t["files"] is None else None
            if finder and finder["via"] == "claude":
                finder = {"via": "claude", "model": model_for(finder["name"], "simple")} if "claude" in vias else None
            return {"id": t["id"], "locator": finder and {"via": finder["via"], "model": finder["model"]}, "via": ai["via"], "gather": gather, "project": project, "prompt": full_prompt(t), "edit": bool(t["edit"]) and not reviewing,
                    "level": level, "model": model_for(name, level), "web": not project and not reviewing and t["kind"] == "research"}
    return None


def heartbeat(pc, task_id, action):
    with lock:
        sql("UPDATE computers SET beat=? WHERE name=?", time.time(), pc)
        t = one("SELECT * FROM tasks WHERE id=? AND executor=? AND status='running'", task_id, pc)
        if not t:
            return True
        sql("UPDATE tasks SET beat=?, action=? WHERE id=?", time.time(), str(action or "")[:200], task_id)
        return bool(t["cancel"])


LOCATE = "You only locate files. Reply with at most 10 lines, most useful first: path, then a few words on why. Do not do the task."


def locate(pc, task_id, files_map):
    """A cheap API AI reads the project map and names the files. Any trouble returns nothing: the task goes on without it."""
    t = one("SELECT * FROM tasks WHERE id=? AND executor=? AND status='running' AND stage='do'", task_id, pc)
    finder = t and locator(t)
    if not finder or finder["via"] != "api":
        return ""
    try:
        text, cost, tokens, _ = ask_api(finder["name"], f"Task:\n{t['prompt'][:4000]}\n\nProject map:\n{str(files_map)[:12_000]}", "simple", LOCATE)
    except Refused:
        return ""
    sql("UPDATE tasks SET cost=cost+?, tokens=tokens+? WHERE id=?", cost, tokens, task_id)
    return text[:3000]


def report(pc, task_id, status, result="", tokens=0, resets=None, problems="", diff=None, tested=False):
    """Besides the normal endings: 'escalate' (needs a stronger model), 'gathered' (project excerpts) and 'no_quota' (subscription limit reached)."""
    if status not in ("done", "failed", "cancelled", "escalate", "gathered", "no_quota"):
        raise Refused("bad_request", "Invalid status.")
    with lock:
        t = one("SELECT * FROM tasks WHERE id=? AND executor=? AND status='running'", task_id, pc)
        if not t:
            return
        tokens = tokens if type(tokens) is int and 0 <= tokens < 10**12 else 0
        sql("UPDATE tasks SET tokens=tokens+?, check_tokens=check_tokens+? WHERE id=?", tokens, tokens * (t["stage"] == "review"), task_id)
        if status == "gathered":
            if t["cancel"]:
                return finish(task_id, "cancelled", "")
            # edits must go back to the computer whose files the AI saw
            sql("UPDATE tasks SET status='queued', computer=CASE WHEN edit THEN executor ELSE computer END, executor=NULL, action=NULL, files=? "
                "WHERE id=?", str(result)[:40_000], task_id)
            return None
        if status != "no_quota":
            diff = None if diff is None else str(diff)[:40_000]  # None: an older worker that does not send it
            return finish(task_id, status, str(result), problems=str(problems or "")[:4000], diff=diff, tested=tested is True)
        now = time.time()
        resets = resets if isinstance(resets, (int, float)) and now < resets < now + 8 * 86400 else now + 3600
        sql("UPDATE ais SET paused_until=? WHERE name=?", resets, t["reviewer"] if t["stage"] == "review" else t["ai"])
        if t["cancel"]:
            return finish(task_id, "cancelled", "")
        sql("UPDATE tasks SET status='queued', executor=NULL, action=NULL WHERE id=?", task_id)
        reassess()
