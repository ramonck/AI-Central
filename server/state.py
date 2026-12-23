"""Everything the page shows, in one answer: GET /api/state."""
import time
from datetime import datetime

import attachments
import balance
import channels
import created
import github
import people
import projects
import sharing
import shelf
from core import TZ, one, setting, sql
from costs import cap, costs, spent
from orchestrator import computers, explain
from rates import rate
from schedules import list_schedules
from tasks import find_task, housekeeping
from team import ais
from waiting import waiting


def state():
    housekeeping()
    columns = "id,project,prompt,edit,origin,status,stage,executor,action,cancel,created,finished,kind,level,ai,reviewer,cost,tokens,cut,"\
              "project_id,shared,purpose,grp,part,parts,chat,creation,step,started,live,review,verify,notes,rounds,saved,check_cost,check_tokens,"\
              "(SELECT MAX(id) FROM messages WHERE task=tasks.id) said,"\
              "EXISTS(SELECT 1 FROM messages WHERE task=tasks.id AND cost IS NULL AND tokens>0) unpriced"
    start = datetime.now(TZ).replace(day=1, hour=0, minute=0, second=0, microsecond=0).timestamp()
    m = one("SELECT COUNT(*) n, COALESCE(SUM(cost=0 AND NOT EXISTS(SELECT 1 FROM messages m WHERE m.task=tasks.id AND m.cost IS NULL AND m.tokens>0)),0) s, "
            "COALESCE(SUM(tokens),0) t, COALESCE(SUM(check_tokens),0) ct, COALESCE(SUM(check_cost),0) cc FROM tasks WHERE status='done' AND created>=?", start)
    schedules = [dict(s, plan=s["plan"] and explain(s["plan"])) for s in list_schedules()]
    tasks = [dict(t) for t in sql(f"SELECT {columns} FROM tasks WHERE chat<2 ORDER BY id DESC LIMIT 60")]
    given = attachments.named("task", [t["id"] for t in tasks])
    for t in tasks:
        t["attached"] = given.get(t["id"], [])
        t["waiting"] = waiting(find_task(t["id"])) if t["status"] == "queued" else None
    return {
        "now": time.time(), "computers": [c for c in computers() if c["name"] != github.HERE], "ais": ais(), "schedules": schedules,
        "tasks": tasks, "costs": costs(), "balance": balance.view(), "me": people.me(), "shared": sharing.mine(), "projects": projects.overview(), "creations": created.overview(),
        "month": {"tasks": m["n"], "subscription": m["s"], "tokens": m["t"], "check_tokens": m["ct"], "check_cost": m["cc"]},
        "index": shelf.view(), "demo": setting("demo") == "1", "spent": spent(), "cap": cap(), "dollar": rate(),
        "channels": channels.state(), "providers": [p["name"] for p in sql("SELECT name FROM providers ORDER BY name")]}
