"""Pay-per-use spending and its monthly cap, in dollars. Monthly plans count only tokens and quota, never money."""
import time
from datetime import datetime

from core import TZ, insert, lock, one, setting, sql
from team import PLANS


def month():
    return datetime.now(TZ).strftime("%Y-%m")


def spent():
    row = one("SELECT dollars FROM spending WHERE month=?", month())
    return row["dollars"] if row else 0.0


def cap():
    return float(setting("cap", "5"))


def reserve(ai, characters):
    """Set aside what a pay-per-use answer may cost, so that calls made at the same time cannot pass the cap together.
    Returns an id for `release`, or None when it must wait for the others. An AI with no known price waits for all of them."""
    with lock:
        now = time.time()
        sql("DELETE FROM holds WHERE at<?", now - 900)
        held = one("SELECT SUM(dollars) d FROM holds")["d"] or 0
        room = cap() - spent()
        if ai["price_in"] is not None:
            guess = (characters / 3 * ai["price_in"] + 8000 * ai["price_out"]) / 1e6
        else:
            guess = one("SELECT MAX(cost) c FROM messages WHERE sender=?", ai["name"])["c"] or room
        if held and held + guess > room:
            return None
        return insert("INSERT INTO holds(dollars,at) VALUES(?,?)", guess, now)


def release(hold):
    sql("DELETE FROM holds WHERE id=?", hold)


def price(usage, paid, price_in=None, price_out=None):
    """(cost, tokens) of one API answer. Cost is what the provider reports, else an estimate from the owner's prices, else None."""
    try:
        sent, written, total = (max(0, int(usage.get(k) or 0)) for k in ("prompt_tokens", "completion_tokens", "total_tokens"))
        reported = None if usage.get("cost") is None else max(0.0, float(usage["cost"]))
    except (TypeError, ValueError):
        sent = written = total = 0
        reported = None
    tokens = total or sent + written
    if not paid:
        return 0, tokens
    if reported is not None or price_in is None or not tokens:
        return reported, tokens
    # reasoning is billed as output but may appear only in the total
    return (sent * price_in + max(written, tokens - sent) * price_out) / 1e6, tokens


def record_usage(ai, tokens, cost):
    """cost None: a pay-per-use AI whose provider reports no cost and that has no price here."""
    sql("INSERT INTO usage VALUES(?,?,1,?,?,?) ON CONFLICT(day, ai) DO UPDATE SET calls=calls+1, tokens=tokens+excluded.tokens, "
        "cost=cost+excluded.cost, unpriced=unpriced+excluded.unpriced",
        datetime.now(TZ).strftime("%Y-%m-%d"), ai, tokens, cost or 0, int(cost is None))


def record_quota(via, quota):
    """From a program on a computer. Share of each limit of a monthly plan already used, when the program says it. quota: {span: [share from 0 to 1, when it resets]}."""
    ai = one("SELECT name FROM ais WHERE via=?", via)
    for span, value in list(quota.items())[:10] if ai and isinstance(quota, dict) else ():
        if isinstance(value, list) and len(value) == 2 and all(type(v) in (int, float) for v in value) and 0 <= value[0] <= 10:
            sql("INSERT OR REPLACE INTO quotas(ai,span,used,resets,seen) VALUES(?,?,?,?,?)", ai["name"], str(span)[:40], min(value[0], 1), value[1], time.time())


def record_quotas(quotas):
    """What a computer read from its programs since its last call. Older workers send nothing."""
    for via in PLANS:
        record_quota(via, quotas.get(via) if isinstance(quotas, dict) else None)


def costs():
    """This month per AI, split into pay per use (money) and included (tokens and quota). Free API AIs count as included."""
    today, now = datetime.now(TZ).strftime("%Y-%m-%d"), time.time()
    plans = {a["name"] for a in sql("SELECT name FROM ais WHERE NOT paid")}
    rows = [dict(r) for r in sql("SELECT ai, SUM(cost) cost, SUM(tokens) tokens, SUM(calls) calls, SUM(unpriced) unpriced, "
                                 "SUM(cost*(day=?)) cost_today, SUM(tokens*(day=?)) tokens_today, SUM(calls*(day=?)) calls_today "
                                 "FROM usage WHERE day LIKE ? GROUP BY ai", today, today, today, today[:7] + "%")]
    paid = [r for r in rows if r["cost"] or r["unpriced"] or r["ai"] not in plans]
    included = [dict(r, quota=[dict(q) for q in sql("SELECT span, used, resets FROM quotas WHERE ai=? AND resets>? ORDER BY resets", r["ai"], now)])
                for r in rows if r not in paid]
    return {"paid": sorted(paid, key=lambda r: (-r["cost"], -r["tokens"])), "included": sorted(included, key=lambda r: -r["tokens"])}
