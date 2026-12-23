"""Why a queued task has not started yet."""
import time

from balance import full_until
from core import Refused, one, sql
from api import AT_ONCE
from costs import cap, spent
from orchestrator import WAIT, check_level, choose, computers, from_github, gave_up
from parallel import held
from team import known_ai
from vision import handed


def waiting(t):
    """Why a queued task has not started, as a code the interface translates; None when it is about to start."""
    first = held(t)
    if first:
        return {"code": first}
    reviewing = t["stage"] == "review"
    name, project = t["reviewer"] if reviewing else t["ai"], None if reviewing else t["project"]
    ai = one("SELECT * FROM ais WHERE name=?", name)
    applying = t["stage"] == "apply"  # an API AI wrote edits; the computer with the files saves them
    if not applying and (not ai or not ai["enabled"]):
        return {"code": "ai_off", "ai": name}
    until = 0 if applying else max(ai["paused_until"], full_until(ai, check_level(t) if reviewing else t["level"]))
    if until > time.time():
        return {"code": "quota", "ai": name, "until": until}
    if not applying and ai["via"] == "api" and (not project or t["files"] is not None):
        if ai["paid"] and spent() >= cap():
            return {"code": "cap", "ai": name}
        return {"code": "turn", "ai": name} if one("SELECT COUNT(*) n FROM tasks WHERE status='running' AND executor IS NULL")["n"] >= AT_ONCE else None
    handed_over = not applying and not reviewing and ai["via"] != "api" and from_github(project, ai["via"], bool(t["edit"]))
    if handed_over:  # the server brings the files: any computer with this AI will do
        project = None
    able = [c for c in computers() if (applying or ai["via"] == "api" or ai["via"] in c["vias"] and (reviewing or not t["pictures"] or handed(ai["via"], c["vias"]))) and (reviewing or handed_over or t["computer"] in (None, c["name"]))
            and (not project or any(p["name"] == project and (p["edit"] or not t["edit"]) for p in c["projects"]))]
    if not able:
        return {"code": "no_computer", "ai": name}
    awake = [c["name"] for c in able if c["online"]]
    if awake:
        busy = {r["executor"]: r["n"] for r in sql("SELECT executor, COUNT(*) n FROM tasks WHERE status='running' GROUP BY executor")}
        return {"code": "turn", "ai": name} if all(busy.get(c["name"], 0) >= c["slots"] for c in able if c["online"]) else None
    out = {"code": "offline", "ai": name, "computers": [c["name"] for c in able]}
    if not applying and not ai["paid"] and (t["review"] if reviewing else not t["pinned"]):  # after WAIT, choose() may hand it to a pay-per-use AI
        try:
            other = choose(t["kind"], "medium" if reviewing else t["level"], None if reviewing else t["project"], None if reviewing else t["computer"],
                           exclude=t["ai"] if reviewing else None, urgent=True, edit=bool(t["edit"]) and not reviewing, skip=() if reviewing else gave_up(t),
                           see=bool(t["pictures"]) and not reviewing)
            if known_ai(other)["paid"]:
                out.update(then=other, until=t["created"] + WAIT)
        except Refused:
            pass
    return out
