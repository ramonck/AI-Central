"""Pay-per-use spending, its monthly cap and what each AI used."""
from datetime import datetime

from core import TZ, one, setting, sql


def month():
    return datetime.now(TZ).strftime("%Y-%m")


def spent():
    row = one("SELECT dollars FROM spending WHERE month=?", month())
    return row["dollars"] if row else 0.0


def cap():
    return float(setting("cap", "5"))


def price(ai, usage):
    """(cost, tokens) of one API answer. Cost is what the provider reports, else an estimate from the owner's prices, else None."""
    sent, written = int(usage.get("prompt_tokens") or 0), int(usage.get("completion_tokens") or 0)
    tokens = int(usage.get("total_tokens") or sent + written)
    if not ai["paid"]:
        return 0, tokens
    if usage.get("cost") is not None:
        return float(usage["cost"]), tokens
    if ai["price_in"] is None or not tokens:
        return None, tokens
    # reasoning is billed as output but may appear only in the total
    return (sent * ai["price_in"] + max(written, tokens - sent) * ai["price_out"]) / 1e6, tokens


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
