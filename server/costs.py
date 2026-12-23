"""Pay-per-use spending, its monthly cap and what each AI used."""
import time
from datetime import datetime

from core import TZ, insert, lock, one, setting, sql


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


def costs():
    today = datetime.now(TZ).strftime("%Y-%m-%d")
    total = "COALESCE(SUM(cost),0) cost, COALESCE(SUM(tokens),0) tokens, COALESCE(SUM(calls),0) calls, COALESCE(SUM(unpriced),0) unpriced"
    return {"today": dict(one(f"SELECT {total} FROM usage WHERE day=?", today)),
            "month": dict(one(f"SELECT {total} FROM usage WHERE day LIKE ?", today[:7] + "%")),
            "ais": [dict(r) for r in sql(f"SELECT ai, {total} FROM usage WHERE day LIKE ? GROUP BY ai ORDER BY 2 DESC, 3 DESC", today[:7] + "%")]}
