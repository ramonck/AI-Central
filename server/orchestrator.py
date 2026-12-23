"""Chooses the cheapest AI that can do a task."""
import json
import os
import re
import time

from core import KINDS, LEVELS, OFFLINE_AFTER, Refused, one, sql
from costs import cap, spent
from talk import CENTRAL, say
from team import CLAUDE_MODELS, ais, has_key, known_ai

WAIT = 60 * int(os.environ.get("SKYNET_WAIT_MINUTES", 60))  # wait for a computer before paying per use
# Plain rules, no model call: deciding costs zero tokens.

HARD = re.compile(r"arquitet|architect|refactor|refator|refactoriz|migra|securit|seguran|segurid|strateg|estrat[eé]g|"
                  r"contract|contrat|concurren|concorr|performance|desempenho|rendimiento|investig|root cause", re.I)
SIMPLE = re.compile(r"^\W*(summar|translat|list|fix (the )?(typo|spelling)|rewrit|format|classif|extract|renam|resum|traduz|traduc|"
                    r"corrij|corrig|reescrev|reescrib|extra[eií]|renome|renombr)", re.I)


def guess_level(prompt, kind):
    if HARD.search(prompt):
        return "hard"
    if kind != "code" and len(prompt) < 2000 and SIMPLE.search(prompt):
        return "simple"
    return "medium"


def computers():
    now = time.time()
    return [{"name": c["name"], "online": now - c["beat"] < OFFLINE_AFTER, "projects": json.loads(c["projects"]),
             "vias": json.loads(c["vias"])} for c in sql("SELECT * FROM computers ORDER BY name")]


def choose(kind, level, project=None, computer=None, ai=None, exclude=None, urgent=False, created=None, edit=False):
    """Pick from whatever is available, one AI or many. Order: ready and already paid for, then waiting
    for one of those, then pay per use."""
    now, pcs = time.time(), [c for c in computers() if computer in (None, c["name"])]
    if project:
        pcs = [c for c in pcs if any(p["name"] == project for p in c["projects"])]
    shared = project and any(p.get("patch") if edit else p["share"] for c in pcs for p in c["projects"] if p["name"] == project)

    def usable(a):
        """Can this AI ever do it with the current setup?"""
        if a["via"] == "claude" or not project or shared:  # other AIs only see excerpts, and only of shared projects
            return has_key(a) if a["via"] == "api" else any(a["via"] in c["vias"] for c in pcs)
        return False

    if ai:
        row = known_ai(ai)
        if not row["enabled"]:
            raise Refused("ai_disabled", f"{ai} is disabled.")
        if row["via"] == "api" and not has_key(row):
            raise Refused("no_key", "The key of this provider is missing on the server.")
        if project and not usable(row):
            raise Refused("needs_share", f"{ai} cannot open this project. AIs other than Claude need a project marked as shared.")
        return ai
    able = [a for a in ais() if a["enabled"] and a["name"] != exclude and (exclude or kind in a["kinds"]) and usable(a)]
    if project:  # Claude searches the files itself, so it needs less context than excerpts
        able.sort(key=lambda a: a["via"] != "claude")
    funded = [a for a in able if a["paused_until"] < now]

    def fit(a):  # the lowest level that is enough, else the most capable
        distance = LEVELS.index(a["level"] or level) - LEVELS.index(level)
        return distance < 0, abs(distance)

    def ready(a):
        needs = [c for c in pcs if c["online"] and (a["via"] == "api" or a["via"] in c["vias"])]
        return bool(needs) or (a["via"] == "api" and not project)

    included = sorted((a for a in funded if not a["paid"]), key=fit) if not project else [a for a in funded if not a["paid"]]
    for a in included:
        if ready(a):
            return a["name"]
    paid = sorted((a for a in funded if a["paid"]), key=lambda a: (not ready(a), *fit(a), a["priority"]))
    if spent() >= cap():
        paid = []
    if included and (not paid or (not urgent and now - (created or now) < WAIT)):
        return included[0]["name"]
    for options in (paid, included, able):  # last resort: wait for whoever comes back first
        if options:
            if options is able:
                options = [a for a in able if not a["paid"] or spent() < cap()]
                if not options:
                    break
                return min(options, key=lambda a: a["paused_until"])["name"]
            return options[0]["name"]
    if exclude:
        raise Refused("no_reviewer", "No other AI is available to review.")
    if project:
        raise Refused("no_project_ai", "No available AI can do this in the project. AIs other than Claude need a project marked as shared.")
    raise Refused("no_ai_ready", f"No AI is available for '{kind}'. Connect a computer, add an AI or check the monthly cap.")


def plan(project, kind, prompt="", ai=None, review=False, level=None, computer=None, urgent=False, edit=False):
    if kind not in KINDS or (level and level not in LEVELS) or not isinstance(review, bool) or not isinstance(urgent, bool):
        raise Refused("bad_request", "Invalid kind, level, review or urgent.")
    level = level or guess_level(prompt, kind)
    who = choose(kind, level, project, computer, ai, urgent=urgent, edit=edit)
    return {"ai": who, "reviewer": choose(kind, "medium", exclude=who, urgent=urgent) if review else None, "level": level}


def model_for(ai, level):
    row = one("SELECT * FROM ais WHERE name=?", ai)
    return row and (row["model"] or (CLAUDE_MODELS[level] if row["via"] == "claude" else None))


def explain(p):
    """Add what the interface needs to show the plan."""
    def info(name, level):
        row = known_ai(name)
        return {"name": name, "paid": bool(row["paid"]), "model": model_for(name, level) if row["via"] == "claude" else None}
    return {"level": p["level"], "ai": info(p["ai"], p["level"]), "reviewer": info(p["reviewer"], "medium") if p["reviewer"] else None}


def plan_text(p):
    x = explain(p)
    label = lambda a: f"{a['name']} ({a['model'] + ', ' if a['model'] else ''}{'pay per use' if a['paid'] else 'included'})"
    return f"Level {x['level']}: {label(x['ai'])} does it" + (f", {label(x['reviewer'])} reviews" if x["reviewer"] else "")


def reassess():
    """Queued tasks are re-planned until they start, because quota, computers and AIs change."""
    for t in sql("SELECT * FROM tasks WHERE status='queued'"):
        reviewing = t["stage"] == "review"
        if t["stage"] == "apply" or (t["pinned"] and not reviewing):
            continue
        try:
            if reviewing:
                new = choose(t["kind"], "medium", exclude=t["ai"], urgent=bool(t["urgent"]), created=t["created"])
            else:
                new = choose(t["kind"], t["level"], t["project"], t["computer"], urgent=bool(t["urgent"]), created=t["created"],
                             edit=bool(t["edit"]))
        except Refused:
            continue
        column = "reviewer" if reviewing else "ai"
        if new != t[column]:
            sql(f"UPDATE tasks SET {column}=? WHERE id=? AND status='queued'", new, t["id"])
            if not reviewing or one("SELECT 1 FROM messages WHERE task=? AND type='review'", t["id"]):  # else finish() tells who reviews
                say(t["id"], CENTRAL, new, "switch", t[column], model_for(new, "medium" if reviewing else t["level"]))
