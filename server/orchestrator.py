"""Chooses the cheapest AI that can do a task, sparing the plans that were used most (balance.py)."""
import json
import os
import re
import time

import vision
from balance import full_until, strains
from core import KINDS, LEVELS, OFFLINE_AFTER, Refused, one, sql
from costs import cap, spent
from github import HERE
from talk import CENTRAL, say
from team import CLAUDE_MODELS, ais, has_key, known_ai

WAIT = 60 * int(os.environ.get("SKYNET_WAIT_MINUTES", 60))  # wait for a computer before paying per use
ESCALATE, ASK = "NEED_STRONGER_MODEL", "NEED_ANSWER"  # what an AI replies instead of guessing (also in computer/commands.py)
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
             "vias": json.loads(c["vias"]), "slots": c["slots"] or 1, "can": (c["can"] or "").split()} for c in sql("SELECT * FROM computers ORDER BY name")]


def from_github(project, via, edit=False):
    """Does an AI of this kind get this repository from the server, as text? Yes when no computer has it in a folder that this AI may use there."""
    return bool(project and "/" in project) and not any(
        p["name"] == project and (via == "api" or via in c["vias"]) and (p["edit"] or not edit) and (via == "claude" or p.get("patch" if edit else "share"))
        for c in computers() if c["name"] != HERE for p in c["projects"])


def blind(ai=None):
    if any(ai is None or a["name"] == ai["name"] for a in vision.unknown()):
        raise Refused("vision_wait", "Finding out which of your AIs can see pictures. Try again in a few seconds.")
    raise Refused("no_vision", "None of your connected AIs can see pictures. Connect one that can, such as Gemini, OpenAI or Claude on your computer, "
                  "or remove the picture.")


def choose(kind, level, project=None, computer=None, ai=None, exclude=None, urgent=False, created=None, edit=False,
           skip=(), keep=None, see=False):
    """Pick from whatever is available, one AI or many. Order: ready and already paid for, then waiting
    for one of those, then pay per use. `skip`: already failed at this task. `keep`: has it now, and stays unless another is clearly better.
    `see`: the request has pictures, so only an AI that sees them can do it."""
    now, everyone = time.time(), computers()
    pcs = [c for c in everyone if computer in (None, c["name"])]
    if project:
        pcs = [c for c in pcs if any(p["name"] == project for p in c["projects"])]
    shared = project and any(p.get("patch") if edit else p["share"] for c in pcs for p in c["projects"] if p["name"] == project)

    def runs(a, c):
        return a["via"] in c["vias"] and (not see or vision.handed(a["via"], c["vias"]))

    def places(a):
        """The computers where this AI can do it: with a repository that the server hands over as text, any that runs the AI."""
        here = any(c["name"] == HERE and (p.get("patch") or not edit) for c in pcs for p in c["projects"] if p["name"] == project)
        return everyone if a["via"] != "api" and here and from_github(project, a["via"], edit) else pcs

    def usable(a):
        """Can this AI ever do it with the current setup?"""
        if see and not (a["sees"] if a["via"] == "api" else any(runs(a, c) for c in places(a))):
            return False
        if a["via"] == "claude" or not project or shared:  # other AIs only see excerpts, and only of shared projects
            return has_key(a) if a["via"] == "api" else any(runs(a, c) for c in places(a))
        return False

    if ai:
        row = known_ai(ai)
        if not row["enabled"]:
            raise Refused("ai_disabled", f"{ai} is disabled.")
        if row["via"] == "api" and not has_key(row):
            raise Refused("no_key", "The key of this provider is missing on the server.")
        row = next(a for a in ais() if a["name"] == row["name"])
        if see and not usable(row) and (row["sees"] is not None or row["via"] != "api"):
            raise Refused("ai_blind", f"{ai} cannot see pictures. Choose another AI or leave it on automatic.")
        if see and not usable(row):
            blind(row)
        if project and not usable(row):
            raise Refused("needs_share", f"{ai} cannot open this project. AIs other than Claude need a project marked as shared.")
        return ai
    able = [a for a in ais() if a["enabled"] and a["name"] != exclude and a["name"] not in skip and (exclude or kind in a["kinds"]) and usable(a)]
    if see and not able and not skip:
        blind()
    back = {a["name"]: max(a["paused_until"], full_until(a, level)) for a in able}
    funded, strain = [a for a in able if back[a["name"]] < now], strains(level)

    def fit(a):  # the lowest level that is enough, else the most capable
        distance = LEVELS.index(a["level"] or level) - LEVELS.index(level)
        return distance < 0, abs(distance)

    def turn(a):
        """Who goes first among the plans that are good enough: the one with most room, in steps, so that work does not jump around."""
        # Claude searches the files itself, while others see only excerpts: it leaves a project only when it is well ahead of the others
        worse = 0 if not project or a["via"] == "claude" else 0.5 if edit or level == "hard" else 0.2
        return round(10 * (strain.get(a["name"], 0) + worse)) - (a["name"] == keep), bool(worse)

    def ready(a):
        needs = [c for c in places(a) if c["online"] and (a["via"] == "api" or runs(a, c))]
        return bool(needs) or (a["via"] == "api" and not project)

    included = sorted((a for a in funded if not a["paid"]), key=turn if project else lambda a: (*fit(a), *turn(a)))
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
                return min(options, key=lambda a: back[a["name"]])["name"]
            return options[0]["name"]
    if exclude:
        raise Refused("no_reviewer", "No other AI is available to review.")
    if project:
        raise Refused("no_project_ai", "No available AI can do this in the project. AIs other than Claude need a project marked as shared.")
    raise Refused("no_ai_ready", f"No AI is available for '{kind}'. Connect a computer, add an AI or check the monthly cap.")


def is_shared(project):
    return any(p["name"] == project and p["share"] for c in computers() for p in c["projects"])


def ready_ais(project, level=None):
    """AIs that can answer right now and may see content of this project."""
    now, online, paid = time.time(), {v for c in computers() if c["online"] for v in c["vias"]}, spent() < cap()
    return [a for a in ais() if a["enabled"] and max(a["paused_until"], full_until(a, level)) < now and (paid or not a["paid"])
            and (a["via"] == "claude" or not project or is_shared(project)) and (has_key(a) if a["via"] == "api" else a["via"] in online)]


def check_level(t):
    return "medium" if t["review"] or t["edit"] or t["level"] == "hard" else "simple"


def checker(t):
    """Who checks the work: free before paid, then the cheapest that is enough, then someone other than the author.
    With a single AI, it checks its own work in a new conversation. Whoever failed at this task already is left out."""
    wanted, strain = LEVELS.index(check_level(t)), strains(check_level(t))

    def key(a):
        distance = LEVELS.index(a["level"] or LEVELS[wanted]) - wanted
        return bool(a["paid"]), distance < 0, abs(distance), a["name"] == t["ai"], \
            round(10 * strain.get(a["name"], 0)) - (a["name"] == t["reviewer"])
    able = sorted((a for a in ready_ais(t["project"], check_level(t)) if a["name"] not in gave_up(t)), key=key)
    return able[0]["name"] if able else None


def locator(t):
    """A cheaper AI that only points to the files, so the main one reads less. None when nobody is cheaper."""
    if t["level"] == "simple" or t["rounds"]:
        return None
    main = one("SELECT * FROM ais WHERE name=?", t["ai"])
    able = [a for a in ready_ais(t["project"]) if a["paid"] <= main["paid"] and (
        not a["model"] if a["via"] == "claude" else a["via"] == "api" and a["level"] == "simple" and a["name"] != t["ai"])]
    return min(able, key=lambda a: (a["paid"], a["priority"])) if able else None


def plan(project, kind, prompt="", ai=None, review=False, level=None, computer=None, urgent=False, edit=False, see=False):
    if kind not in KINDS or (level and level not in LEVELS) or not isinstance(review, bool) or not isinstance(urgent, bool):
        raise Refused("bad_request", "Invalid kind, level, review or urgent.")
    level = level or guess_level(prompt, kind)
    who = choose(kind, level, project, computer, ai, urgent=urgent, edit=edit, see=see)
    return {"ai": who, "reviewer": choose(kind, "medium", exclude=who, urgent=urgent) if review else None, "level": level}


def model_for(ai, level):
    row = one("SELECT * FROM ais WHERE name=?", ai)
    return row and (row["model"] or (CLAUDE_MODELS[level] if row["via"] == "claude" else None))


def explain(p):
    """Add what the interface needs to show the plan."""
    def info(name, level):
        row = known_ai(name)
        return {"name": name, "paid": bool(row["paid"]), "model": model_for(name, level) if row["via"] == "claude" else None}
    return {"level": p["level"], "check": p["level"] != "simple" and not p["reviewer"], "ai": info(p["ai"], p["level"]), "reviewer": info(p["reviewer"], "medium") if p["reviewer"] else None}


def plan_text(p):
    x = explain(p)
    label = lambda a: f"{a['name']} ({a['model'] + ', ' if a['model'] else ''}{'pay per use' if a['paid'] else 'included'})"
    return f"Level {x['level']}: {label(x['ai'])} does it" + (f", {label(x['reviewer'])} reviews" if x["reviewer"] else ", then a quick check" if x["check"] else "")


def gave_up(t):
    """What already went wrong with a task: names of AIs that failed it, '*' for a computer that went away."""
    return (t["gave_up"] or "").split("\n") if t["gave_up"] else []


def reassess():
    """Queued tasks are re-planned until they start, because quota, computers and AIs change."""
    for t in sql("SELECT * FROM tasks WHERE status='queued'"):
        reviewing = t["stage"] == "review"
        if t["stage"] == "apply" or (t["pinned"] and not reviewing):
            continue
        try:
            if reviewing and not t["review"]:
                new = checker(t) or t["reviewer"]
            elif reviewing:
                new = choose(t["kind"], "medium", exclude=t["ai"], urgent=bool(t["urgent"]), created=t["created"], skip=gave_up(t), keep=t["reviewer"])
            else:
                new = choose(t["kind"], t["level"], t["project"], t["computer"], urgent=bool(t["urgent"]), created=t["created"],
                             edit=bool(t["edit"]), skip=gave_up(t), keep=t["ai"], see=bool(t["pictures"]))
        except Refused:
            continue
        column = "reviewer" if reviewing else "ai"
        if new != t[column]:
            sql(f"UPDATE tasks SET {column}=? WHERE id=? AND status='queued'", new, t["id"])
            if not reviewing or one("SELECT 1 FROM messages WHERE task=? AND type='review'", t["id"]):  # else finish() tells who reviews
                say(t["id"], CENTRAL, new, "switch", t[column], model_for(new, check_level(t) if reviewing else t["level"]))
