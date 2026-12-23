"""The AIs: add, enable, remove, pin a model."""

from core import KINDS, LEVELS, Refused, VALID_MODEL, VALID_NAME, one, sql

CLAUDE_MODELS = {"simple": "haiku", "medium": "sonnet", "hard": "opus"}  # Codex changes reasoning effort instead


def ais():
    return [dict(a, kinds=a["kinds"].split(",")) for a in sql("SELECT * FROM ais ORDER BY priority, name")]


def has_key(ai):
    return bool(one("SELECT 1 FROM providers WHERE name=?", ai["provider"]))


def save_ai(name, model, kinds, level="medium", priority=5, provider="openrouter", paid=True,
            price_in=None, price_out=None):
    """Add or update an API AI. Claude and ChatGPT subscriptions are built in and used only when a computer offers them."""
    if not isinstance(name, str) or not VALID_NAME.match(name):
        raise Refused("bad_name", "Invalid name: use plain letters, numbers, spaces, dots or hyphens.")
    if not isinstance(model, str) or not VALID_MODEL.match(model):
        raise Refused("bad_model", "Invalid model: copy the exact name from the provider.")
    if not isinstance(kinds, list) or not kinds or any(k not in KINDS for k in kinds):
        raise Refused("bad_kinds", "Choose what it is good at: " + ", ".join(KINDS))
    if level not in LEVELS or type(priority) is not int or not 1 <= priority <= 99:
        raise Refused("bad_level", "Invalid level or priority.")
    if not isinstance(paid, bool) or not one("SELECT 1 FROM providers WHERE name=?", provider):
        raise Refused("no_provider", "Set up this provider on the server first: ai-central provider NAME")
    if any(p is not None and (type(p) not in (int, float) or not 0 <= p <= 10_000) for p in (price_in, price_out)) \
            or (price_in is None) != (price_out is None):
        raise Refused("bad_price", "Fill in both prices, in US$ per million tokens, or neither.")
    old = one("SELECT via FROM ais WHERE name=?", name)
    if old and old["via"] != "api":
        raise Refused("name_taken", "That name belongs to a subscription AI.")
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


def remove_ai(name):
    if known_ai(name)["via"] != "api":
        raise Refused("builtin", "Subscription AIs can be disabled, not removed.")
    sql("DELETE FROM ais WHERE name=?", name)


def pin_model(name, model):
    """Fix the Claude model. Empty means the orchestrator picks one by task level."""
    if known_ai(name)["via"] != "claude" or (model and (not isinstance(model, str) or not VALID_MODEL.match(model))):
        raise Refused("bad_model", "Invalid model.")
    sql("UPDATE ais SET model=? WHERE name=?", model or None, name)
