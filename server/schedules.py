"""Daily and weekly schedules."""
import re
import time
from datetime import datetime, timedelta

import attachments
from core import DAYS, Refused, TZ, insert, lock, one, sql
from orchestrator import plan
from projects import ensure, folder
from tasks import check, create_task

MAX_SCHEDULES = 50


def next_run(frequency, day, hour, after=None):
    now = datetime.fromtimestamp(after or time.time(), TZ)
    h, m = map(int, hour.split(":"))
    target = now.replace(hour=h, minute=m, second=0, microsecond=0)
    if frequency == "weekly":
        target += timedelta(days=(DAYS.index(day) - now.weekday()) % 7)
    if target <= now:
        target += timedelta(days=7 if frequency == "weekly" else 1)
    return target.timestamp()


def create_schedule(prompt, frequency, hour, day=None, project=None, kind="text", level=None, ai=None, review=False,
                    edit=False, computer=None, urgent=False, attached=None):
    project, computer = project or None, computer or None
    if frequency not in ("daily", "weekly") or not isinstance(hour, str) or not re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", hour) \
            or (frequency == "weekly" and day not in DAYS):
        raise Refused("bad_schedule", "Use daily or weekly, a time such as 08:30 and, for weekly, a weekday.")
    if project:
        ensure(project)
    check(folder(project, edit), prompt, edit, computer)
    given = attachments.check(attached or [])
    p = plan(folder(project), kind, prompt, ai, review, level, computer, edit=edit, see=any(f["pictures"] for f in given))
    with lock:
        if one("SELECT COUNT(*) n FROM schedules")["n"] >= MAX_SCHEDULES:
            raise Refused("queue_full", "There are too many schedules.")
        when = next_run(frequency, day, hour)
        made = insert("INSERT INTO schedules(project,prompt,kind,level,ai,review,edit,computer,frequency,day,hour,enabled,next) "
               "VALUES(?,?,?,?,?,?,?,?,?,?,?,1,?)",
               project, prompt.strip(), kind, level, ai or None, int(review), int(edit), computer, frequency,
               day if frequency == "weekly" else None, hour, when)
        attachments.link([f["id"] for f in given], "schedule", made)
        return p, when


def change_schedule(schedule_id, action):
    s = one("SELECT * FROM schedules WHERE id=?", schedule_id) if type(schedule_id) is int else None
    if not s:
        raise Refused("no_schedule", "Schedule not found.")
    if action == "delete":
        attachments.unlink("schedule", schedule_id)
        sql("DELETE FROM schedules WHERE id=?", schedule_id)
    elif action == "pause":
        sql("UPDATE schedules SET enabled=0 WHERE id=?", schedule_id)
    elif action == "resume":
        sql("UPDATE schedules SET enabled=1, next=? WHERE id=?", next_run(s["frequency"], s["day"], s["hour"]), schedule_id)
    else:
        raise Refused("bad_request", "Use pause, resume or delete.")


def list_schedules():
    out = []
    for s in sql("SELECT * FROM schedules ORDER BY enabled DESC, next"):
        item = dict(s, plan=None, problem=None)
        try:
            item["plan"] = plan(folder(s["project"]), s["kind"], s["prompt"], s["ai"], bool(s["review"]), s["level"], s["computer"],
                                edit=bool(s["edit"]), see=any(f["pictures"] for f in attachments.of("schedule", s["id"])))
        except Refused as e:
            item["problem"] = {"code": e.code, "error": str(e)}
        out.append(item)
    return out


def run_schedules(start=create_task):
    """Run what is due. After downtime each schedule runs once, without piling up."""
    now = time.time()
    for s in sql("SELECT * FROM schedules WHERE enabled=1 AND next<=?", now):
        sql("UPDATE schedules SET next=? WHERE id=?", next_run(s["frequency"], s["day"], s["hour"]), s["id"])
        if one("SELECT 1 FROM tasks WHERE schedule=? AND status IN ('queued','running')", s["id"]):
            continue
        try:
            start(s["prompt"], project=s["project"], kind=s["kind"], level=s["level"], ai=s["ai"], review=bool(s["review"]), edit=bool(s["edit"]),
                  computer=s["computer"], origin="schedule", schedule=s["id"],
                  attached=[f["id"] for f in attachments.of("schedule", s["id"])])
        except Refused as e:
            sql("INSERT INTO tasks(project_id,project,prompt,edit,origin,status,created,finished,kind,ai,schedule,result) "
                "VALUES((SELECT id FROM projects WHERE name=?),?,?,?,'schedule','failed',?,?,?,?,?,?)", s["project"], s["project"], s["prompt"], s["edit"], now, now, s["kind"], s["ai"],
                s["id"], "Did not run: " + str(e))
