"""What the computers call: next task, heartbeat, report."""
import json
import time
from itertools import islice

import github
import optimize
from api import EDITS, ask_api, settle
from attachments import pictures_for
from balance import full_until
from core import Refused, VALID_NAME, lock, one, sql
from costs import record_quota, record_usage
from orchestrator import check_level, from_github, locator, model_for, reassess
from parallel import held
from talk import CENTRAL, say
from team import PLANS, known_ai
from tasks import finish, full_prompt, housekeeping
from vision import handed

def next_task(pc, projects, vias, slots=1, can=()):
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
    t = pick_task(pc, known, vias, slots, can)
    return t and dict(t, project=folders.get(t["project"], t["project"]))


def pick_task(pc, projects, vias, slots, can):
    housekeeping()
    slots, can = slots if type(slots) is int and 1 <= slots <= 8 else 1, [w for w in ("measure", "undo", "rules") if isinstance(can, (list, tuple)) and w in can]
    vias = [v for v in (*PLANS, "pictures") if isinstance(vias, list) and v in vias]  # pictures: this version of the worker can hand them to the AI
    clean = [{"name": p["name"], "edit": p.get("edit") is True, "share": p.get("share") is True,
              "patch": p.get("patch") is True, **({"why": p["why"]} if p.get("why") in ("git", "repository") else {})} for p in projects
             if VALID_NAME.match(str(p.get("name", ""))) or github.name_of(p.get("name"))]
    allowed, shared = {p["name"]: p["edit"] for p in clean}, {p["name"] for p in clean if p["share"]}
    patchable = {p["name"] for p in clean if p["edit"] and p["share"] and p["patch"]}  # may receive edits written by other AIs
    with lock:
        sql("INSERT INTO computers(name,projects,vias,beat,slots,can) VALUES(?,?,?,?,?,?) ON CONFLICT(name) DO UPDATE SET projects=excluded.projects, vias=excluded.vias, "
            "beat=excluded.beat, slots=excluded.slots, can=excluded.can", pc, json.dumps(clean), json.dumps(vias), time.time(), slots, " ".join(can))
        free = optimize.next_chore(pc, can, allowed)
        if free:
            return free
        reassess()
        for t in sql("SELECT * FROM tasks WHERE status='queued' ORDER BY id"):
            if held(t) or (t["rules"] and "rules" not in can and t["stage"] != "review"):
                continue
            rules = json.loads(t["rules"]) if t["rules"] else None
            if t["stage"] == "apply":  # an API AI wrote the edits; the computer that has the files checks and saves them
                if t["project"] in patchable and t["computer"] in (None, pc):
                    sql("UPDATE tasks SET status='running', executor=?, started=?, beat=?, action='', live=0 WHERE id=?", pc, time.time(), time.time(), t["id"])
                    return {"id": t["id"], "via": "apply", "project": t["project"], "prompt": t["patch"], "edit": True, "level": t["level"], "rules": rules}
                continue
            reviewing = t["stage"] == "review"
            name = t["reviewer"] if reviewing else t["ai"]
            ai = one("SELECT * FROM ais WHERE name=? AND enabled=1 AND paused_until<?", name, time.time())
            project = None if reviewing else t["project"]
            # an API AI works on the server, but a computer must first pick the project excerpts
            gather = bool(ai and ai["via"] == "api" and project and t["files"] is None)
            handed_over = bool(ai and ai["via"] != "api" and from_github(project, ai["via"], bool(t["edit"])))
            if handed_over and t["files"] is None:  # the server reads the repository, then any computer with this AI answers from the text
                if pc != github.HERE:
                    continue
                gather = True
            elif handed_over:
                project = None
            level = check_level(t) if reviewing else t["level"]
            if not ai or (ai["via"] not in vias and not gather) or full_until(ai, level) > time.time():
                continue
            see = 0 if reviewing or gather else t["pictures"]
            if see and not handed(ai["via"], vias):
                continue
            if project and ai["via"] != "claude" and project not in (patchable if t["edit"] else shared):
                continue
            if project and (project not in allowed or (t["edit"] and not allowed[project]) or t["computer"] not in (None, pc)):
                continue
            now = time.time()
            sql("UPDATE tasks SET status='running', executor=?, started=?, beat=?, action='', live=0 WHERE id=?", pc, now, now, t["id"])
            finder = locator(t) if project and t["files"] is None else None
            if finder and finder["via"] == "claude":
                finder = {"via": "claude", "model": model_for(finder["name"], "simple")} if "claude" in vias else None
            return {"id": t["id"], "via": ai["via"], "locator": finder and {"via": finder["via"], "model": finder["model"]}, "gather": gather, "pictures": bool(see),
                    "project": project, "prompt": full_prompt(t) + (EDITS if handed_over and t["edit"] else ""), "words": t["prompt"], "rules": None if handed_over and not gather else rules, "edit": bool(t["edit"]) and not reviewing and (gather or not handed_over),
                    "edits": handed_over and bool(t["edit"]) and not gather,
                    "level": level, "model": model_for(name, level), "web": not t["project"] and not reviewing and t["kind"] == "research"}
    return None


def heartbeat(pc, task_id, action, tokens=0):
    with lock:
        sql("UPDATE computers SET beat=? WHERE name=?", time.time(), pc)
        t = one("SELECT * FROM tasks WHERE id=? AND executor=? AND status='running'", task_id, pc)
        if not t:
            return True
        sql("UPDATE tasks SET beat=?, action=?, live=? WHERE id=?", time.time(), str(action or "")[:200], whole(tokens), task_id)
        return bool(t["cancel"])


LOCATE = "You only locate files. Reply with at most 10 lines, most useful first: path, then a few words on why. Do not do the task."


def locate(pc, task_id, files_map):
    """A cheap API AI reads the project map and names the files. Any trouble returns nothing: the task goes on without it."""
    t = one("SELECT * FROM tasks WHERE id=? AND executor=? AND status='running' AND stage='do'", task_id, pc)
    finder, began = t and locator(t), time.time()
    if not finder or finder["via"] != "api":
        return ""
    try:
        text, cost, tokens, _ = ask_api(finder["name"], f"Task:\n{t['prompt'][:4000]}\n\nProject map:\n{str(files_map)[:12_000]}", "simple", LOCATE)
    except Refused:
        return ""
    sql("UPDATE tasks SET cost=cost+?, tokens=tokens+? WHERE id=?", cost or 0, tokens, task_id)
    say(task_id, finder["name"], t["ai"], "locate", text, None, tokens, cost, time.time() - began)
    return text[:3000]


def picture(pc, task_id, n):
    """Picture number n of the task this computer is doing now, and of no other. None after the last."""
    t = one("SELECT * FROM tasks WHERE id=? AND executor=? AND status='running' AND stage='do'", task_id, pc)
    found = next(islice(pictures_for(task_id), whole(n), None), None) if t and t["pictures"] else None
    return found and {"type": found[0], "data": found[1]}


def whole(n):
    return n if type(n) is int and 0 <= n < 10**12 else 0


def report(pc, task_id, status, result="", tokens=0, resets=None, problems="", diff=None, tested=False,
           untouched=False, limit=None):
    """Besides the normal endings: 'escalate' (needs a stronger model), 'gathered' (project excerpts) and 'no_quota' (subscription limit reached).
    `limit`: which one was reached. `untouched`: failed before changing any file."""
    if status not in ("done", "failed", "cancelled", "escalate", "gathered", "no_quota"):
        raise Refused("bad_request", "Invalid status.")
    with lock:
        t = one("SELECT * FROM tasks WHERE id=? AND executor=? AND status='running'", task_id, pc)
        if not t:
            return
        reviewing, tokens = t["stage"] == "review", whole(tokens)
        ai = t["reviewer"] if reviewing else t["ai"]
        sql("UPDATE tasks SET tokens=tokens+?, check_tokens=check_tokens+?, live=0 WHERE id=?", tokens, tokens * reviewing, task_id)
        if t["stage"] != "apply" and (status != "gathered" or tokens):
            finder = locator(t) if status == "gathered" else None  # the computer used a cheap AI to choose the excerpts
            record_usage(finder["name"] if finder else ai, tokens, 0)
        if status == "gathered":
            if t["cancel"]:
                return finish(task_id, "cancelled", "")
            # edits must go back to the computer whose files the AI saw
            sql("UPDATE tasks SET status='queued', computer=CASE WHEN edit THEN executor ELSE computer END, executor=NULL, action=NULL, files=? "
                "WHERE id=?", str(result)[:100_000], task_id)
            say(task_id, CENTRAL, ai, "files", pc)
            return None
        if status == "done" and t["stage"] == "do" and t["edit"] and t["computer"] == github.HERE:  # edits as text: GitHub gets them after the check
            return settle(t, ai, str(result), False, True, tokens, 0)
        if status != "no_quota":
            diff = None if diff is None else str(diff)[:40_000]  # None: an older worker that does not send it
            return finish(task_id, status, str(result), *(() if t["stage"] == "apply" else (tokens, 0)),
                          problems=str(problems or "")[:4000], diff=diff, tested=tested is True, untouched=untouched is True)
        now = time.time()
        resets = resets if isinstance(resets, (int, float)) and now < resets < now + 8 * 86400 else now + 3600
        # a weekly limit of one Claude model leaves the other models free
        one_model = str(limit) in ("seven_day_opus", "seven_day_sonnet")
        if one_model:
            record_quota("claude", {limit: [1, resets]})
        else:
            sql("UPDATE ais SET paused_until=? WHERE name=?", resets, ai)
        if t["cancel"]:
            return finish(task_id, "cancelled", "")
        say(task_id, ai, CENTRAL, "quota", tokens=tokens, cost=0)
        sql("UPDATE tasks SET status='queued', executor=NULL, action=NULL WHERE id=?", task_id)
        reassess()
        if one_model and not full_until(known_ai(ai), check_level(t) if reviewing else t["level"]):
            sql("UPDATE ais SET paused_until=? WHERE name=?", resets, ai)  # it was another model than expected: do not run in circles
