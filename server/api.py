"""AIs reached by an API: one task stage at a time."""
import time

from attachments import pictures_for
from core import LEVELS, Refused, lock, one, sql
from costs import cap, month, price, record_usage, spent
from orchestrator import ASK, ESCALATE, check_level, choose, reassess
from providers import MAX_SECONDS, ApiError, chat
from talk import CENTRAL, say
from tasks import finish, full_prompt

BRIEF = "Reply in the language of the request, result first, to the point, without repeating the request."
DOUBT = f" If something essential is missing and guessing would be risky, reply only {ASK}: and the question."
STRONGER = f" If the task needs a more capable model, reply only {ESCALATE}."
EDITS = """ You cannot open or test files. Change them only with blocks in this exact format, one per change, and explain in at most 5 lines:
<<<<<<< path/of/file
whole lines copied exactly from the excerpt, enough to be unique in the file (empty to create a file)
=======
the new lines
>>>>>>>
"""


class Unavailable(Refused):
    """The provider cannot answer now, so another AI may take over."""


def charge(name, usage, paid, price_in=None, price_out=None):
    """Add one answer to this month's spending and to what this AI used. Returns (cost, tokens); cost None means unknown."""
    cost, tokens = price(usage, paid, price_in, price_out)
    sql("INSERT INTO spending VALUES(?,?) ON CONFLICT(month) DO UPDATE SET dollars=dollars+excluded.dollars", month(), cost or 0)
    record_usage(name, tokens, cost)
    return cost, tokens


def check_cap(paid):
    if paid and spent() >= cap():
        raise Refused("cap", f"The monthly cap of US$ {cap():.2f} was reached.")


def ask_api(name, prompt, level="medium", system=BRIEF, pictures=()):
    """Returns (text, cost, tokens, cut)."""
    ai = one("SELECT a.*, p.url, p.key FROM ais a JOIN providers p ON p.name=a.provider WHERE a.name=? AND a.enabled=1", name)
    if not ai:
        raise Refused("ai_disabled", f"{name} is disabled, was removed, or its provider has no key.")
    check_cap(ai["paid"])
    try:
        text, cut, usage = chat(ai["provider"], ai["url"], ai["key"], ai["model"], system, prompt, level, pictures)
    except ApiError as e:
        raise Unavailable(e.code, f"{name}: {e}.")
    return (text, *charge(name, usage, ai["paid"], ai["price_in"], ai["price_out"]), cut)


def test_api(provider, model, paid, name=None, price_in=None, price_out=None):
    """One tiny question before an AI is added: proves the key, the model name and the credits."""
    check_cap(paid)
    p = one("SELECT * FROM providers WHERE name=?", provider)
    try:
        usage = chat(provider, p["url"], p["key"], model, "Reply only: ok", "ok", "simple")[2]
    except ApiError as e:
        raise Refused(e.code, f"{model}: {e}.")
    charge(name or model, usage, paid, price_in, price_out)


def can_escalate(t, name):
    """Asking for a stronger model only makes sense when another AI would take over."""
    if t["pinned"] or t["level"] == "hard":
        return False
    try:
        return choose(t["kind"], LEVELS[LEVELS.index(t["level"]) + 1], t["project"], t["computer"], urgent=bool(t["urgent"]),
                      created=t["created"], edit=bool(t["edit"]), see=bool(t["pictures"])) != name
    except Refused:
        return False


def settle(t, name, text, cut, editing, tokens=None, cost=None):
    """Decide what an answer means: escalate, fail, send edits to the computer, or done."""
    if ESCALATE in text[:60] and t["stage"] != "review":
        finish(t["id"], "escalate", text, tokens, cost)
    elif not text.strip():
        why = "used its whole output limit before answering. Try splitting the task." if cut else "sent an empty answer."
        finish(t["id"], "failed", f"{name} {why}", tokens, cost)
    elif not editing or "\n=======" not in text:
        finish(t["id"], "done", text, tokens, cost)
    elif cut:  # half of an edit could break the project
        finish(t["id"], "failed", f"The answer of {name} was cut off, so no file was changed. Try splitting the task.", tokens, cost)
    else:
        finish(t["id"], "done", "", tokens, cost, diff=text, unsaved=True)  # checked first, then sent to the computer


def work_api():
    """Do one stage assigned to an API AI. True when there was something to do."""
    with lock:
        now = time.time()
        t = one("SELECT t.* FROM tasks t JOIN ais a ON a.name=CASE t.stage WHEN 'review' THEN t.reviewer ELSE t.ai END "
                "WHERE t.status='queued' AND t.stage!='apply' AND a.via='api' AND a.enabled=1 AND a.paused_until<? "
                "AND (t.project IS NULL OR t.files IS NOT NULL OR t.stage='review') ORDER BY t.id LIMIT 1", now)
        if not t:
            return False
        sql("UPDATE tasks SET status='running', executor=NULL, started=?, beat=?, action='', live=0 WHERE id=?", now, now + MAX_SECONDS + 60, t["id"])
    reviewing = t["stage"] == "review"
    name, editing = t["reviewer"] if reviewing else t["ai"], bool(t["edit"]) and not reviewing
    system = BRIEF + ("" if reviewing else DOUBT + (STRONGER if can_escalate(t, name) else "")) + (EDITS if editing else "")
    try:
        text, cost, tokens, cut = ask_api(name, full_prompt(t), check_level(t) if reviewing else t["level"], system,
                                          *([list(pictures_for(t["id"]))] if t["pictures"] and not reviewing else []))
        sql("UPDATE tasks SET cost=cost+?, tokens=tokens+?, check_cost=check_cost+?, check_tokens=check_tokens+?, cut=? WHERE id=?",
            cost or 0, tokens, (cost or 0) * reviewing, tokens * reviewing, t["cut"] if reviewing else int(cut), t["id"])
        settle(dict(t, started=now), name, text, cut, editing, tokens, cost)
    except Unavailable as e:
        with lock:
            sql("UPDATE ais SET paused_until=? WHERE name=?", time.time() + 900, name)
            sql("UPDATE tasks SET status='queued' WHERE id=? AND status='running' AND cancel=0", t["id"])
            say(t["id"], name, CENTRAL, "unavailable", f"{e.code}\n{e}")  # the page translates the code
            reassess()
            after = one("SELECT * FROM tasks WHERE id=?", t["id"])
            if after["status"] == "queued" and (after["reviewer"] if reviewing else after["ai"]) == name:  # nobody else can take it
                sql("UPDATE tasks SET status='running' WHERE id=?", t["id"])
                sql("UPDATE ais SET paused_until=0 WHERE name=?", name)  # so the next task is tried at once
            finish(t["id"], "failed", str(e))
    except Refused as e:
        finish(t["id"], "failed", str(e))
    return True
