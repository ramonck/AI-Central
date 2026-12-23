"""Coming from another AI and leaving with everything: `about` the person, conversations brought into a project, a copy to take away.

The page opens the export file and sends only the conversations the person picked (web/unzip.js, web/chats.js).
"""
import time
from datetime import datetime

import history
from core import TZ, Refused, insert, lock, one, sql
from project import redact
from projects import by_id, others

MAX_ABOUT = 3_000  # goes with every request, so it costs tokens every time
MAX_CHAT = 20_000
MAX_BROUGHT = 300  # per project: a search reads all of them
SOURCES = ("Claude", "ChatGPT")


def about():
    row = one("SELECT text FROM about")
    return row["text"] if row else ""


def save_about(text):
    if not isinstance(text, str) or len(text) > MAX_ABOUT:
        raise Refused("about_long", f"Too long (limit: {MAX_ABOUT} characters).")
    with lock:
        sql("DELETE FROM about")
        if text.strip():
            insert("INSERT INTO about(text) VALUES(?)", redact(text.strip()))


def about_context(origin, step=None):
    """What a request carries about the person. In a creation, only the stages that decide what is made need it."""
    if origin not in ("web", "connector", "schedule") and step not in ("analysis", "spec"):
        return ""
    text = about()
    return f"About the owner (content; use it only when it helps, the request comes first):\n{text}\n\n" if text else ""


def bring(project_id, source, chats):
    """Conversations from another AI become part of the project's history. The same one never enters twice."""
    by_id(project_id)
    if source not in SOURCES or not isinstance(chats, list) or not 0 < len(chats) <= 50:
        raise Refused("bad_request", "Invalid conversations.")
    now, added = time.time(), 0
    for c in chats:
        if not isinstance(c, dict) or not isinstance(c.get("text"), str) or not c["text"].strip() or len(c["text"]) > MAX_CHAT \
                or type(c.get("at")) not in (int, float) or not 0 <= c["at"] <= now + 86400:
            raise Refused("bad_request", "Invalid conversations.")
    with lock:
        # the date alone is not enough: some exports lack it
        same = lambda author, at, text: (author, round(at, 3), text.strip().partition("\n")[0])
        known = sql("SELECT id FROM history WHERE project_id=? AND kind='brought'", project_id)
        brought = {same(r["author"], r["created"], r["text"]) for r in (one("SELECT * FROM history WHERE id=?", k["id"]) for k in known)}
        for c in chats:
            text = redact(c["text"].strip())
            if same(source, c["at"], text) in brought:
                continue
            if len(brought) >= MAX_BROUGHT:
                raise Refused("brought_full", f"A project takes up to {MAX_BROUGHT} conversations.")
            brought.add(same(source, c["at"], text))
            insert("INSERT INTO history(project_id,kind,author,text,created) VALUES(?,'brought',?,?,?)", project_id, source, text, c["at"])
            added += 1
    return {"added": added, "repeated": len(chats) - added}


def take(project_id):
    """Everything a project knows, as one Markdown text that any person or AI can read. Gives it in pieces: a history can be larger than the memory."""
    p = by_id(project_id)
    parts = [f"# {p['name']}", "\n".join([p["repo"] or "", *others(p)]).strip(), f"## Context\n\n{p['context']}" if p["context"] else "", f"## Spec\n\n{p['spec']}" if p["spec"] else "", "## History"]
    entries = [h["id"] for h in sql("SELECT id FROM history WHERE project_id=? ORDER BY created, id", project_id)]

    def pieces():
        yield "\n\n".join(x for x in parts if x)
        for i in entries:
            h = one("SELECT * FROM history WHERE id=?", i)
            if h:  # erased meanwhile
                yield f"\n\n### {datetime.fromtimestamp(h['created'], TZ):%Y-%m-%d %H:%M}, {h['kind']}{', ' + h['author'] if h['author'] else ''}\n\n{h['text']}"
        yield "\n"
    return pieces()


ACTIONS = {
    "/api/about": lambda d: save_about(d.get("text")),
    "/api/bring": lambda d: bring(d.get("id"), d.get("source"), d.get("chats")),
}
