"""Spec first: before files change, an AI writes the project's spec, and then the request runs by itself.
The owner is asked only when neither the project nor its history has the context."""
import json

import history
from core import Refused, lock, one, sql
from projects import MAX_SPEC, by_id, ensure, folder
from schedules import create_schedule
from tasks import NEED_CONTEXT, check, create_task


def request(prompt, spec=False, frequency=None, hour=None, day=None, **options):
    """The door for every request of the owner. Returns (what was made, its id or first run, plan)."""
    project = options.get("project")
    row = ensure(project) if project else None
    first = bool(row and not row["spec"] and options.get("edit"))
    if frequency:
        options.pop("origin", None)
        p, when = create_schedule(prompt, frequency, hour, day, **options)
        return "schedule", when, p
    if not row or not (first or spec is True):
        return ("task", *create_task(prompt, **options))
    check(folder(project, options.get("edit", False)), prompt, options.get("edit", False), options.get("computer"))
    draft = {k: v for k, v in options.items() if k in ("project", "kind", "level", "ai", "urgent", "computer", "origin", "parent", "schedule", "attached")}
    return ("spec", *create_task(prompt, purpose="spec", run=json.dumps({"version": row["version"], "options": dict(options, prompt=prompt)}), **draft))


def question(t):
    return t["result"].strip()[len(NEED_CONTEXT):].strip(" :\n")


def advance():
    """Called by the engine: turn each finished draft into the project's spec and start the request it was for."""
    for t in sql("SELECT * FROM tasks WHERE purpose='spec' AND status='done' ORDER BY id"):
        text, run = (t["result"] or "").strip(), json.loads(t["run"])
        if text.startswith(NEED_CONTEXT):
            sql("UPDATE tasks SET purpose='ask' WHERE id=?", t["id"])
            history.settle_draft(t["id"])
            history.remember(t["project_id"], "question", t["ai"], question(t), t["id"])
            continue
        try:
            if by_id(t["project_id"])["version"] != run["version"]:  # another request changed the spec meanwhile: write on top of it
                request(spec=True, **run["options"])
                sql("UPDATE tasks SET purpose='spec_no' WHERE id=?", t["id"])
            else:
                accept(t["project_id"], text[:MAX_SPEC], t["id"], t["ai"])
        except Refused as e:
            if e.code != "queue_full":  # a full queue is tried again later; the rest needs the owner
                sql("UPDATE tasks SET purpose='held' WHERE id=?", t["id"])
                history.remember(t["project_id"], "failure", t["ai"], str(e), t["id"])


def pending(project_id):
    """What waits for the owner: the newest question, or a spec whose request could not start. Usually None."""
    t = one("SELECT id, prompt, result, ai, purpose FROM tasks WHERE project_id=? AND purpose IN ('ask','held') ORDER BY id DESC LIMIT 1", project_id)
    return t and {"task": t["id"], "prompt": t["prompt"], "text": question(t) if t["purpose"] == "ask" else t["result"], "ai": t["ai"], "question": t["purpose"] == "ask"}


def waiting_task(project_id, task_id, purpose):
    t = one("SELECT * FROM tasks WHERE id=? AND project_id=? AND purpose=?", task_id, project_id, purpose)
    if not t:
        raise Refused("no_task", "This was already decided.")
    return t


def answer(project_id, task_id, text):
    """The owner's reply to a question: the spec is written again, now with the answer."""
    if not isinstance(text, str) or not text.strip():
        raise Refused("no_prompt", "Write the answer.")
    with lock:
        t = waiting_task(project_id, task_id, "ask")
        options = json.loads(t["run"])["options"]
        options["prompt"] = f"{options['prompt']}\n\n{question(t)}\n{text.strip()}"
        made = request(spec=True, **options)
        sql("UPDATE tasks SET purpose='spec_ok' WHERE id=?", task_id)
        history.remember(project_id, "decision", "", text.strip(), task_id)
        return made[2]


def accept(project_id, text, task_id=None, author=""):
    """Save a new version of the spec, written by an AI or by the owner. With task_id, the request it was for then runs."""
    by_id(project_id)
    if not isinstance(text, str) or not text.strip():
        raise Refused("no_spec", "Write the spec.")
    if len(text) > MAX_SPEC:
        raise Refused("spec_long", f"The spec is too long (limit: {MAX_SPEC} characters).")
    with lock:
        t = waiting_task(project_id, task_id, "spec" if author else "held") if task_id is not None else None
        sql("BEGIN")
        try:
            sql("UPDATE projects SET spec=?, version=version+1 WHERE id=?", text.strip(), project_id)
            history.remember(project_id, "spec", author, text.strip(), task_id)
            p = None
            if t:
                history.settle_draft(task_id)
                sql("UPDATE tasks SET purpose='spec_ok' WHERE id=?", task_id)
                p = create_task(purpose="build", **json.loads(t["run"])["options"])[1]
            sql("COMMIT")
        except BaseException:
            sql("ROLLBACK")
            raise
        return p


def discard(project_id):
    sql("UPDATE tasks SET purpose='spec_no' WHERE project_id=? AND purpose IN ('ask','held')", by_id(project_id)["id"])
