"""Why a queued task has not started yet."""
import time

from core import Refused, one, sql
from costs import cap, spent
from orchestrator import WAIT, choose, computers
from team import known_ai


def waiting(t):
    """Why a queued task has not started, as a code the interface translates; None when it is about to start."""
    reviewing = t["stage"] == "review"
    name, project = t["reviewer"] if reviewing else t["ai"], None if reviewing else t["project"]
    ai = one("SELECT * FROM ais WHERE name=?", name)
    applying = t["stage"] == "apply"  # an API AI wrote edits; the computer with the files saves them
    if not applying and (not ai or not ai["enabled"]):
        return {"code": "ai_off", "ai": name}
    if not applying and ai["paused_until"] > time.time():
        return {"code": "quota", "ai": name, "until": ai["paused_until"]}
    if not applying and ai["via"] == "api" and (not project or t["files"] is not None):
        if ai["paid"] and spent() >= cap():
            return {"code": "cap", "ai": name}
        return {"code": "turn", "ai": name} if one("SELECT 1 FROM tasks WHERE status='running' AND executor IS NULL") else None
    able = [c for c in computers() if (applying or ai["via"] == "api" or ai["via"] in c["vias"] and (reviewing or not t["pictures"] or "pictures" in c["vias"])) and (reviewing or t["computer"] in (None, c["name"]))
            and (not project or any(p["name"] == project and (p["edit"] or not t["edit"]) for p in c["projects"]))]
    if not able:
        return {"code": "no_computer", "ai": name}
    awake = [c["name"] for c in able if c["online"]]
    if awake:
        busy = {r["executor"] for r in sql("SELECT executor FROM tasks WHERE status='running'")}
        return {"code": "turn", "ai": name} if busy.issuperset(awake) else None
    out = {"code": "offline", "ai": name, "computers": [c["name"] for c in able]}
    if not applying and not ai["paid"] and (t["review"] if reviewing else not t["pinned"]):  # after WAIT, choose() may hand it to a pay-per-use AI
        try:
            other = choose(t["kind"], "medium" if reviewing else t["level"], project, None if reviewing else t["computer"],
                           exclude=t["ai"] if reviewing else None, urgent=True, edit=bool(t["edit"]) and not reviewing, see=bool(t["pictures"]) and not reviewing)
            if known_ai(other)["paid"]:
                out.update(then=other, until=t["created"] + WAIT)
        except Refused:
            pass
    return out
