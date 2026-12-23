"""Spec first: no AI changes files before the owner approves the project's spec."""
import json

import history
from core import Refused, lock, one, sql
from projects import MAX_SPEC, by_id, ensure, folder
from schedules import create_schedule
from tasks import check, create_task


def request(prompt, spec=False, frequency=None, hour=None, day=None, **options):
    """The door for every request of the owner. Returns (what was made, its id or first run, plan)."""
    project = options.get("project")
    row = ensure(project) if project else None
    first = bool(row and not row["spec"] and options.get("edit"))
    if frequency:
        if first:
            raise Refused("needs_spec", "Approve this project's spec before scheduling changes to its files.")
        options.pop("origin", None)
        p, when = create_schedule(prompt, frequency, hour, day, **options)
        return "schedule", when, p
    if not row or not (first or spec is True):
        return ("task", *create_task(prompt, **options))
    check(folder(project, options.get("edit", False)), prompt, options.get("edit", False), options.get("computer"))
    draft = {k: v for k, v in options.items() if k in ("project", "kind", "level", "ai", "urgent", "computer", "origin", "parent")}
    return ("spec", *create_task(prompt, purpose="spec", run=json.dumps(dict(options, prompt=prompt)), **draft))


def pending(project_id):
    """The newest draft waiting for the owner, or None."""
    t = one("SELECT id, prompt, result, ai FROM tasks WHERE project_id=? AND purpose='spec' AND status='done' ORDER BY id DESC LIMIT 1", project_id)
    return t and {"task": t["id"], "prompt": t["prompt"], "text": t["result"], "ai": t["ai"]}


def approve(project_id, text, task_id=None):
    """Save a spec written or accepted by the owner. With task_id, the request that led to the draft then runs."""
    by_id(project_id)
    if not isinstance(text, str) or not text.strip():
        raise Refused("no_spec", "Write the spec.")
    if len(text) > MAX_SPEC:
        raise Refused("spec_long", f"The spec is too long (limit: {MAX_SPEC} characters).")
    with lock:
        t = None
        if task_id is not None:
            t = one("SELECT * FROM tasks WHERE id=? AND project_id=? AND purpose='spec' AND status='done'", task_id, project_id)
            if not t:
                raise Refused("no_task", "This draft was already decided.")
        sql("BEGIN")
        try:
            sql("UPDATE projects SET spec=?, version=version+1 WHERE id=?", text.strip(), project_id)
            history.remember(project_id, "spec", "", text.strip(), task_id)
            p = None
            if t:
                sql("UPDATE tasks SET purpose='spec_ok' WHERE project_id=? AND purpose='spec' AND status='done'", project_id)
                p = create_task(purpose="build", **json.loads(t["run"]))[1]
            sql("COMMIT")
        except BaseException:
            sql("ROLLBACK")
            raise
        return p


def discard(project_id):
    sql("UPDATE tasks SET purpose='spec_no' WHERE project_id=? AND purpose='spec' AND status='done'", by_id(project_id)["id"])
