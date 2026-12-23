"""AIs reached by an OpenAI-style chat completions API."""
import json
import time
import urllib.error
import urllib.request

from core import Refused, lock, one, sql
from costs import cap, month, price, record_usage, spent
from orchestrator import reassess
from talk import CENTRAL, say
from tasks import finish, full_prompt

# Any service with an OpenAI-style chat completions endpoint works; these are shortcuts.
PRESETS = {
    "openrouter": "https://openrouter.ai/api/v1/chat/completions",
    "openai": "https://api.openai.com/v1/chat/completions",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
    "grok": "https://api.x.ai/v1/chat/completions",
}
MAX_OUTPUT_TOKENS = 3_000
ESCALATE = "NEED_STRONGER_MODEL"
BRIEF = ("Reply in the language of the request, result first, to the point, without repeating the request. "
         f"If the task needs a more capable model, reply only {ESCALATE}.")


class Unavailable(Refused):
    """The provider cannot answer now, so another AI may take over."""


def ask_api(name, prompt):
    ai = one("SELECT a.*, p.url, p.key FROM ais a JOIN providers p ON p.name=a.provider WHERE a.name=? AND a.enabled=1", name)
    if not ai:
        raise Refused("ai_disabled", f"{name} is disabled, was removed, or its provider has no key.")
    if ai["paid"] and spent() >= cap():
        raise Refused("cap", f"The monthly cap of US$ {cap():.2f} was reached.")
    limit = "max_completion_tokens" if ai["provider"] == "openai" else "max_tokens"
    body = {"model": ai["model"], limit: MAX_OUTPUT_TOKENS,
            "messages": [{"role": "system", "content": BRIEF}, {"role": "user", "content": prompt}]}
    headers = {"Content-Type": "application/json", **({"Authorization": "Bearer " + ai["key"]} if ai["key"] else {})}
    try:
        with urllib.request.urlopen(urllib.request.Request(ai["url"], json.dumps(body).encode(), headers), timeout=240) as r:
            data = json.loads(r.read(5_000_000))
        text, usage = data["choices"][0]["message"]["content"], data.get("usage") or {}
        cost, tokens = price(ai, usage)
    except urllib.error.HTTPError as e:
        why = {400: "request refused; check the model name", 401: "key rejected", 402: "no credits or key limit reached",
               404: "model not found", 429: "limit reached or too many requests"}.get(e.code, f"error {e.code}")
        raise Unavailable("api", f"{name}: {why}.")
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        raise Unavailable("api", f"{name} did not answer properly.")
    sql("INSERT INTO spending VALUES(?,?) ON CONFLICT(month) DO UPDATE SET dollars=dollars+excluded.dollars", month(), cost or 0)
    record_usage(name, tokens, cost)
    return text or "", cost, tokens


def work_api():
    """Do one stage assigned to an API AI. True when there was something to do."""
    with lock:
        now = time.time()
        t = one("SELECT t.* FROM tasks t JOIN ais a ON a.name=CASE t.stage WHEN 'review' THEN t.reviewer ELSE t.ai END "
                "WHERE t.status='queued' AND a.via='api' AND a.enabled=1 AND a.paused_until<? "
                "AND (t.project IS NULL OR t.files IS NOT NULL OR t.stage='review') ORDER BY t.id LIMIT 1", now)
        if not t:
            return False
        sql("UPDATE tasks SET status='running', executor=NULL, started=?, beat=?, action='', live=0 WHERE id=?", now, now + 300, t["id"])
    reviewing = t["stage"] == "review"
    name = t["reviewer"] if reviewing else t["ai"]
    try:
        text, cost, tokens = ask_api(name, full_prompt(t))
        sql("UPDATE tasks SET cost=cost+?, tokens=tokens+? WHERE id=?", cost or 0, tokens, t["id"])
        finish(t["id"], "escalate" if ESCALATE in text[:60] and not reviewing else "done", text, tokens, cost)
    except Unavailable as e:
        with lock:
            sql("UPDATE ais SET paused_until=? WHERE name=?", time.time() + 900, name)
            sql("UPDATE tasks SET status='queued' WHERE id=? AND status='running' AND cancel=0", t["id"])
            say(t["id"], name, CENTRAL, "unavailable", str(e))
            reassess()
            after = one("SELECT * FROM tasks WHERE id=?", t["id"])
            if after["status"] == "queued" and (after["reviewer"] if reviewing else after["ai"]) == name:  # nobody else can take it
                sql("UPDATE tasks SET status='running' WHERE id=?", t["id"])
            finish(t["id"], "failed", str(e))
    except Refused as e:
        finish(t["id"], "failed", str(e))
    return True


