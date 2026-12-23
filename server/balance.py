"""Spreads the work over the monthly plans, so that all of them last until their limits reset. Plain rules: no AI, no tokens."""
import json
import time
from datetime import datetime, timedelta

from core import Refused, TZ, setting, sql
from team import CLAUDE_MODELS, ais

SHORT, WEEK = 5 * 3600, 7 * 86400
LENGTHS = {"five_hour": SHORT, "seven_day": WEEK, "month": 30 * 86400}
NEAR = 0.8  # from here on, a short limit starts to push work to other AIs
AHEAD = 0.1  # this far from an even pace, the page says so
ENOUGH = 100_000  # tokens in a week before they say anything about who is used more


def is_on():
    return setting("balance", "1") == "1"


def switch(on):
    if not isinstance(on, bool):
        raise Refused("bad_request", "on must be true or false.")
    sql("INSERT OR REPLACE INTO settings VALUES('balance',?)", str(int(on)))


def length(span):
    return WEEK if span.startswith("seven_day") else LENGTHS.get(span)


def limits(ai, level=None):
    """The limits in force that count for this level: a weekly limit of one Claude model matters only when that model is used."""
    model = ai["model"] or CLAUDE_MODELS.get(level)
    return [q for q in sql("SELECT * FROM quotas WHERE ai=? AND resets>?", ai["name"], time.time())
            if "overage" not in q["span"] and (q["span"] in LENGTHS or not q["span"].startswith("seven_day_") or q["span"] == f"seven_day_{model}")]


def full_until(ai, level=None):
    """When a used up limit resets, or 0. Going on would fail or be charged as extra usage."""
    return max((q["resets"] for q in limits(ai, level) if q["used"] >= 1), default=0)


def pace(q):
    """How far use is ahead of an even pace: 0.2 is 20 points more than the time that has passed."""
    return q["used"] - even(q)


def even(q):
    return min(1, max(0, 1 - (q["resets"] - time.time()) / length(q["span"])))


def week_tokens():
    since = (datetime.now(TZ) - timedelta(days=6)).strftime("%Y-%m-%d")
    return {r["ai"]: r["n"] for r in sql("SELECT ai, SUM(tokens) n FROM usage WHERE day>=? GROUP BY ai", since)}


def guess(ai, plans, tokens):
    """For a plan that does not say how much is left: its share of the tokens of the last 7 days against an equal share. Only an estimate."""
    total = sum(tokens.get(a["name"], 0) for a in plans)
    if len(plans) < 2 or total < ENOUGH:
        return 0
    return max(-0.3, min(0.3, tokens.get(ai["name"], 0) / total - 1 / len(plans)))


def in_use():
    """The plans that are enabled and that some computer, or a key, really offers."""
    offered = {v for c in sql("SELECT vias FROM computers") for v in json.loads(c["vias"])} | {"api"}
    return [a for a in ais() if a["enabled"] and not a["paid"] and a["via"] in offered]


def strains(level=None):
    """{AI: how much it should be spared}, for every plan. 0 is an even pace, negative has room to spare."""
    if not is_on():
        return {}
    plans, tokens, out = in_use(), week_tokens(), {}
    for a in plans:
        now = limits(a, level)
        long = [pace(q) for q in now if (length(q["span"]) or 0) > SHORT]
        near = max((q["used"] - NEAR for q in now if (length(q["span"]) or 0) <= SHORT), default=0)
        out[a["name"]] = (max(long) if long else guess(a, plans, tokens)) + 5 * max(0, near)
    return out


def view():
    """What the page shows for each plan."""
    plans, tokens, rows = in_use(), week_tokens(), []
    for a in plans:
        now = [q for q in sql("SELECT * FROM quotas WHERE ai=? AND resets>? ORDER BY resets", a["name"], time.time())]
        long = [pace(q) for q in now if q["span"] in LENGTHS and length(q["span"]) > SHORT]
        lead = max(long) if long else guess(a, plans, tokens)
        full = max(full_until(a), a["paused_until"] if a["paused_until"] > time.time() else 0)
        rows.append({"ai": a["name"], "tokens": tokens.get(a["name"], 0), "full": full, "reported": bool(long),
                     "state": "full" if full else "ahead" if lead > AHEAD else "spare" if lead < -AHEAD else "even",
                     "limits": [{"span": q["span"], "used": q["used"], "resets": q["resets"], "seen": q["seen"],
                                 "even": round(even(q), 2) if length(q["span"]) else None} for q in now]})
    return {"on": is_on(), "plans": rows}
