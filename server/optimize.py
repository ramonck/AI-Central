"""Optimize first: measures each project's repository for free and, when it is not ready for AI, makes that the project's first task.
projects.prep: NULL not measured, 'measure', 'due' waiting for the first request, 'tidy' being optimized, 'again' measuring the result, 'ok'."""
import json
import time

import projects
from core import Refused, insert, lock, one, sql
from orchestrator import choose
from parallel import able, start, state
from tasks import cancel_task
from team import known_ai

FIRST = (None, "measure", "due", "tidy")
MAX_SPLITS = 4
LARGEST = 30_000  # tokens; moving more than this in one task costs more than it saves
DAY = 86400
NUMBERS = ("files", "tokens", "guide_tokens", "covers", "big_count", "complex_count", "typical")

INDEX = """Write {guide}, the file every AI reads before working in this project, so that it finds the right file without exploring. At most 6000 characters:
- one line on what the project is, and the commands to run and test it
- the index: one line per code file, with its path and what is in it. For a folder of many similar files, one line with the folder's path ending in /
- the rules a newcomer would break, only those you saw in the project
Keep every instruction the file already has. State only what you saw. Write in the language of the project's own documentation. Change no other file."""
SPLIT = """{file} has about {size} tokens, and an AI pays for all of them each time it opens it. Move its functions and classes, unchanged, to new files by subject, \
each under 4000 tokens. {file} stays, and still offers every name it offered, now imported from the new files. The software must behave exactly the same: \
rename nothing, fix nothing, add nothing. Do not change tests or {guide}."""
SIMPLIFY = """In {file}, divide these functions into smaller ones with clear names, because they have too many decisions to change safely: {functions}. \
The software must behave exactly the same: keep every existing name, fix nothing, add nothing. Do not change tests or {guide}."""


def holds(project_id):
    """Does other work of this project wait for the optimization? Only while a computer that can do it is on."""
    row = one("SELECT * FROM projects WHERE id=?", project_id)
    return bool(row and row["prep"] in FIRST and folder(row) and able(folder(row), "measure"))


def folder(row):
    try:
        return projects.folder(row["name"])
    except Refused:
        return None


def view(project_id):
    row = projects.by_id(project_id)
    return dict(row, folder=folder(row))


def put(project_id, prep, ready=None):
    sql("UPDATE projects SET prep=? WHERE id=?", prep, project_id)
    if ready is not None:
        sql("UPDATE projects SET ready=?, measured=? WHERE id=?", json.dumps(ready), time.time(), project_id)


def known(row):
    return json.loads(row["ready"]) if row["ready"] else {}


def chore(row, what, tasks=(), tests=False):
    sql("DELETE FROM chores WHERE project_id=? AND what=?", row["id"], what)
    insert("INSERT INTO chores(project_id,project,what,tasks,tests) VALUES(?,?,?,?,?)", row["id"], folder(row), what, json.dumps(list(tasks)), int(tests))


def next_chore(pc, can, names):
    """Free work for a computer that asked for something to do."""
    for c in sql("SELECT * FROM chores WHERE sent IS NULL OR sent<? ORDER BY id", time.time() - 900):
        first = able(c["project"], c["what"]) if c["project"] in names and c["what"] in can else []
        if first and first[0]["name"] == pc:
            sql("UPDATE chores SET sent=? WHERE id=?", time.time(), c["id"])
            return {"id": c["id"], "via": "chore", "what": c["what"], "project": c["project"], "tasks": json.loads(c["tasks"]), "tests": bool(c["tests"])}
    return None


def clean(found):
    """Only the known fields, with the right types: this comes from another machine."""
    number = lambda v: int(v) if isinstance(v, (int, float)) and 0 <= v < 10**12 else 0
    text = lambda v: str(v)[:300]
    rows = lambda v, size: [[*map(text, r[:-1]), number(r[-1])] for r in (v if isinstance(v, list) else [])[:8] if isinstance(r, list) and len(r) == size]
    return {"ready": found.get("ready") is True, "small": found.get("small") is True, "edit": found.get("edit") is True,
            "problems": [p for p in ("guide", "index", "guide_long", "big", "complex") if p in (found.get("problems") or [])],
            "guide": text(found["guide"]) if found.get("guide") else None, "tests": found["tests"] if found.get("tests") in ("pass", "fail") else None,
            "big": rows(found.get("big"), 2), "complex": rows(found.get("complex"), 3), **{k: number(found.get(k)) for k in NUMBERS}}


def received(chore_id, found):
    """A computer finished a chore."""
    with lock:
        c = one("SELECT * FROM chores WHERE id=?", chore_id)
        row = c and one("SELECT * FROM projects WHERE id=?", c["project_id"])
        if row and isinstance(found, dict):
            sql("DELETE FROM chores WHERE id=?", c["id"])
            put(row["id"], *settle(c["what"], row["prep"], known(row), found))
    return {"ok": True}


def settle(what, was, ready, found):
    """The next (prep, ready) of a project."""
    if what == "undo":
        ready["undone"] = found.get("undone") is True
        if ready["undone"]:
            ready.update(now=ready.get("first"), tasks=None)
        return "ok", ready
    if found.get("error"):
        return "ok", dict(ready, why="error")
    report = clean(found)
    if was != "again":
        ready = {"first": report, "now": report, "force": ready.get("force")}
        if report["ready"]:
            return "ok", ready
        return ("due", ready) if report["edit"] else ("ok", dict(ready, why="read_only"))
    ready["now"] = report
    # the index got old: write it again, at most once a day
    old = "index" in report["problems"] and report["edit"] and ready.get("tasks") and time.time() - ready.get("at", 0) > DAY
    return "due" if old else "ok", ready


def plan(row, ready):
    """The optimization tasks. Code moves only when the project's own tests can prove that nothing changed."""
    report, tasks = ready["now"], []
    guide = report["guide"] if report["guide"] in ("AGENTS.md", "CLAUDE.md", "GEMINI.md") else "AGENTS.md"
    if {"big", "complex"} & set(report["problems"]) and not ready.get("tasks"):
        by = known_ai(choose("code", "medium", folder(row), edit=True))["via"]
        if report["tests"] != "pass":
            ready["why"] = "tests_fail" if report["tests"] else "no_tests"
        elif by != "claude":
            ready["why"] = "needs_claude"
        else:
            split = {name: size for name, size in report["big"] if size <= LARGEST} if "big" in report["problems"] else {}
            hard = {}
            for name, function, _ in report["complex"] if "complex" in report["problems"] else []:
                if name not in split:
                    hard.setdefault(name, []).append(function)
            tasks = [SPLIT.format(file=n, size=size, guide=guide) for n, size in split.items()]
            tasks += [SIMPLIFY.format(file=n, functions=", ".join(f), guide=guide) for n, f in hard.items()]
            tasks = [{"prompt": p, "rules": {"move": True}} for p in tasks[:MAX_SPLITS]]
    if tasks or {"guide", "index", "guide_long"} & set(report["problems"]):
        tasks.append({"prompt": INDEX.format(guide=guide), "rules": {"index": guide}, "needs": list(range(len(tasks)))})
    return tasks


def begin(row):
    ready = known(row)
    try:
        tasks = plan(row, ready)
        group = start(row["name"], tasks, kind="code", level="medium", edit=True, purpose="tidy", origin="optimize") if tasks else None
    except Refused as e:
        if e.code == "queue_full":  # tried again in a moment
            return
        return put(row["id"], "ok", dict(ready, why="no_ai", force=None))
    if not group:
        return put(row["id"], "ok", dict(ready, force=None))
    put(row["id"], "tidy", dict(ready, tasks=[t["id"] for t in state(group)[1]], group=group, at=time.time(), force=None, undone=None))


def advance():
    """Called by the engine: move each project one step."""
    for row in sql("SELECT * FROM projects"):
        with lock:
            row = one("SELECT * FROM projects WHERE id=?", row["id"])
            if not row or not folder(row) or not able(folder(row), "measure"):
                continue
            ready = known(row)
            if row["prep"] is None:
                chore(row, "measure", tests=True)
                put(row["id"], "measure")
            elif row["prep"] == "due" and (ready.get("force") or time.time() - row["created"] < DAY or one(
                    "SELECT 1 FROM tasks WHERE project_id=? AND status='queued'", row["id"])):
                begin(row)
            elif row["prep"] == "tidy" and state(ready.get("group"))[0] != "running":
                ready["done"] = sum(t["status"] == "done" for t in state(ready["group"])[1])
                ready["cost"] = [sum(t["tokens"] or 0 for t in state(ready["group"])[1]), sum(t["cost"] or 0 for t in state(ready["group"])[1])]
                put(row["id"], "again", ready)
                chore(row, "measure")
            elif row["prep"] == "ok" and ready.get("now") and one(
                    "SELECT 1 FROM tasks WHERE project_id=? AND edit=1 AND status='done' AND finished>?", row["id"], row["measured"]) and not one(
                    "SELECT 1 FROM tasks WHERE project_id=? AND status='running'", row["id"]):  # free, so the numbers stay true
                put(row["id"], "again")
                chore(row, "measure")


def act(what, project_id):
    """The owner's buttons."""
    with lock:
        row = projects.by_id(project_id)
        ready = known(row)
        if what == "again" and row["prep"] in ("ok", "due"):
            put(row["id"], None, {"force": True})
        elif what == "skip" and row["prep"] in FIRST:
            for i in ready.get("tasks", []) if row["prep"] == "tidy" else []:
                if one("SELECT 1 FROM tasks WHERE id=?", i):
                    cancel_task(i)
            sql("DELETE FROM chores WHERE project_id=?", row["id"])
            put(row["id"], "ok", dict(ready, why="skipped"))
        elif what == "undo" and row["prep"] == "ok" and ready.get("tasks"):
            if not able(folder(row), "undo"):
                raise Refused("no_computer", "The computer with this project is off.")
            chore(row, "undo", sorted(ready["tasks"], reverse=True))
        else:
            raise Refused("bad_request", "Not possible now.")
