"""The AIs: add, enable, remove, pin a model. Their providers: connect with a key, remove."""
from core import KINDS, LEVELS, Refused, VALID_MODEL, VALID_NAME, lock, one, sql
from providers import PRESETS, ApiError, list_models, preset_url, public_url

PLANS = ("claude", "codex", "muse")  # the programs that a computer can run with a monthly plan
CLAUDE_MODELS = {"simple": "haiku", "medium": "sonnet", "hard": "opus"}  # the others change reasoning effort instead


def ais():
    return [dict(a, kinds=a["kinds"].split(",")) for a in sql(
        "SELECT a.*, v.sees FROM ais a LEFT JOIN vision v ON v.ai=a.name AND v.model=a.model ORDER BY a.priority, a.name")]  # sees: None until it is asked


def has_key(ai):
    return bool(one("SELECT 1 FROM providers WHERE name=?", ai["provider"]))


def save_ai(name, model, kinds, level="medium", priority=5, provider="openrouter", paid=True, test=None, price_in=None, price_out=None):
    """Add or update an API AI. Subscriptions are built in and used only when a computer offers them.
    test(provider, model, paid, name, prices) runs before saving and raises Refused when the AI does not answer."""
    if not isinstance(name, str) or not VALID_NAME.match(name):
        raise Refused("bad_name", "Invalid name: use plain letters, numbers, spaces, dots or hyphens.")
    if not isinstance(model, str) or not VALID_MODEL.match(model):
        raise Refused("bad_model", "Invalid model: copy the exact name from the provider.")
    if not isinstance(kinds, list) or not kinds or any(k not in KINDS for k in kinds):
        raise Refused("bad_kinds", "Choose what it is good at: " + ", ".join(KINDS))
    if level not in LEVELS or type(priority) is not int or not 1 <= priority <= 99:
        raise Refused("bad_level", "Invalid level or priority.")
    if not isinstance(paid, bool) or not one("SELECT 1 FROM providers WHERE name=?", provider):
        raise Refused("no_provider", "Connect this provider first.")
    if any(p is not None and (type(p) not in (int, float) or not 0 <= p <= 10_000) for p in (price_in, price_out)) \
            or (price_in is None) != (price_out is None):
        raise Refused("bad_price", "Fill in both prices, in US$ per million tokens, or neither.")
    old = one("SELECT via FROM ais WHERE name=?", name)
    if old and old["via"] != "api":
        raise Refused("name_taken", "That name belongs to a subscription AI.")
    if test:
        test(provider, model, paid, name, price_in, price_out)
    sql("INSERT INTO ais VALUES(?,'api',?,?,?,1,?,?,?,0,?,?) ON CONFLICT(name) DO UPDATE SET model=excluded.model, "
        "kinds=excluded.kinds, priority=excluded.priority, level=excluded.level, "
        "provider=excluded.provider, paid=excluded.paid, paused_until=0, price_in=excluded.price_in, price_out=excluded.price_out",
        name, model, ",".join(kinds), priority, level, provider, int(paid), price_in, price_out)


def known_ai(name):
    row = one("SELECT * FROM ais WHERE name=?", name) if isinstance(name, str) else None
    if not row:
        raise Refused("no_ai", "AI not found. Available: " + ", ".join(a["name"] for a in ais()))
    return row


def enable_ai(name, enabled):
    known_ai(name)
    if not isinstance(enabled, bool):
        raise Refused("bad_request", "enabled must be true or false.")
    sql("UPDATE ais SET enabled=?, paused_until=0 WHERE name=?", int(enabled), name)
    sql("DELETE FROM quotas WHERE ai=? AND used>=1", name)  # the owner may have a new plan: try it again


def remove_ai(name):
    if known_ai(name)["via"] != "api":
        raise Refused("builtin", "Subscription AIs can be disabled, not removed.")
    sql("DELETE FROM ais WHERE name=?", name)


def pin_model(name, model):
    """Fix the Claude model. Empty means the orchestrator picks one by task level."""
    if known_ai(name)["via"] != "claude" or (model and (not isinstance(model, str) or not VALID_MODEL.match(model))):
        raise Refused("bad_model", "Invalid model.")
    sql("UPDATE ais SET model=? WHERE name=?", model or None, name)


def connect_provider(name, key="", url=None):
    """Check a key typed on the page and save it. Returns the model names, or None when the provider does not list them.
    The key is never sent back. Without a new key, the saved one is used, always with its saved address."""
    if not isinstance(name, str) or not VALID_NAME.match(name) or not isinstance(key, str) or not isinstance(url or "", str):
        raise Refused("bad_name", "Invalid provider name.")
    key, saved = key.strip(), one("SELECT * FROM providers WHERE name=?", name)
    if len(key) > 500 or not key.isascii() or not key.isprintable() or " " in key:
        raise Refused("api_key", "Invalid key: copy it again, without spaces.")
    if saved and not key and not url:
        address, key = saved["url"], saved["key"]
    elif name in PRESETS:
        address = preset_url(name)
    else:
        address = public_url(url or "")
        if not address:
            raise Refused("bad_url", "Invalid address: it must start with https:// and be reachable on the internet.")
    if not key and address.startswith("https://"):
        raise Refused("api_key", "Paste the key of this provider.")
    try:
        models = list_models(address, key)
    except ApiError as e:
        raise Refused(e.code, f"{name}: {e}.")
    sql("INSERT OR REPLACE INTO providers VALUES(?,?,?)", name, address, key)
    return models


def remove_provider(name):
    """Forget a key and the AIs that depend on it."""
    if not isinstance(name, str) or not one("SELECT 1 FROM providers WHERE name=?", name):
        raise Refused("no_provider", "Provider not found.")
    with lock:
        sql("DELETE FROM ais WHERE via='api' AND provider=?", name)
        sql("DELETE FROM providers WHERE name=?", name)
