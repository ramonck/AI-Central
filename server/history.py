"""The permanent record of each project. Requests and answers enter by themselves (triggers in core.protect)."""
import math
import re
import time
import unicodedata
from datetime import datetime

from core import Refused, TZ, insert, one, sql

READ = 3000  # newest entries looked at by a search
TRIM = 3000  # characters of each entry shown in a list
USEFUL = ("answer", "question", "decision", "spec", "brought")
COMMON = set("para como mais esse essa este esta isso quero fazer favor pode sobre quando onde porque tambem todos todas "
             "with that this from what when where please want would should could have into your make about "
             "que uma uns umas dos das por com sem nos nas ele ela sao foi ser ter tem vai meu seu qual quais "
             "the and for are you how our was has not can but all any its "
             "los las una unos unas del con sin son fue hay sus "
             "pero todo hacer quiero puede cuando donde porque tambien".split())


def remember(project_id, kind, author, text, task_id=None):
    return insert("INSERT INTO history(project_id,task_id,kind,author,text,created) VALUES(?,?,?,?,?,?)",
                  project_id, task_id, kind, author, text, time.time())


def settle_draft(task_id):
    """The draft became a spec or a question, which have their own entry."""
    sql("DELETE FROM history WHERE task_id=? AND kind='draft'", task_id)


def timeline(project_id, before=None, limit=30):
    """Newest first. Long texts come cut, with `more` set; `entry` returns the whole."""
    rows = sql("SELECT * FROM history WHERE project_id=? AND id<? ORDER BY id DESC LIMIT ?", project_id, before or 2**62, limit)
    return [dict(r, text=r["text"][:TRIM], more=len(r["text"]) > TRIM) for r in rows]


def entry(entry_id):
    row = one("SELECT * FROM history WHERE id=?", entry_id)
    if not row:
        raise Refused("not_found", "not found")
    return dict(row)


def words_of(text):
    plain = "".join(c for c in unicodedata.normalize("NFKD", text.lower()) if not unicodedata.combining(c))
    return {w[:6] for w in re.findall(r"\w{3,}", plain) if w not in COMMON}


def best_part(text, words, size):
    """The stretch of a long text that shares the most words with the request."""
    text = text.strip()
    if len(text) <= size:
        return text
    starts = range(0, len(text) - size // 2, size // 2)
    at = max(starts, key=lambda i: len(words & words_of(text[i:i + size])))
    return ("..." if at else "") + text[at:at + size] + ("..." if at + size < len(text) else "")


def recall(project, query, limit=4000, newest=False):
    """What this project's past says about `query`, as text for a prompt. Plain word matching: costs no tokens.
    `project` is its id or name. `newest` also brings the last exchange, even if no word matches."""
    if isinstance(project, str):
        row = one("SELECT id FROM projects WHERE name=?", project)
        project = row and row["id"]
    groups, words = {}, words_of(query)
    # one text in memory at a time: a long history can be larger than the memory of the server
    text = lambda r: (one("SELECT text FROM history WHERE id=?", r["id"]) or {"text": ""})["text"]
    for r in sql("SELECT id, task_id, kind, author, created FROM history WHERE project_id=? AND kind!='draft' ORDER BY id DESC LIMIT ?", project, READ):
        groups.setdefault(r["task_id"] if r["task_id"] and r["kind"] != "spec" else ("entry", r["id"]), []).insert(0, r)
    # a request without an outcome teaches nothing, and may be the very task that is asking
    groups = [g for g in groups.values() if any(r["kind"] in USEFUL for r in g)]
    found = [set().union(*(words & words_of(text(r)) for r in g)) for g in groups]
    weight = {w: math.log(1 + len(groups) / sum(w in f for f in found)) for w in words if any(w in f for f in found)}
    scores = [sum(weight[w] for w in f) for f in found]
    order = sorted((i for i in range(len(groups)) if scores[i] > 0), key=lambda i: (-scores[i], i))
    latest = next((i for i, g in enumerate(groups) if g[0]["kind"] != "brought"), None)  # a conversation from another AI is not the last exchange
    if newest and latest is not None:
        order = [latest] + [i for i in order if i != latest]
    out, room = [], limit
    for i in order[:4]:
        size, lines = min(room, max(limit // 3, 400)), []
        for r in groups[i]:
            day = datetime.fromtimestamp(r["created"], TZ).strftime("%Y-%m-%d")
            lines.append(f"[{day}, {r['kind']}, {r['author'] or 'owner'}] " + best_part(text(r), words, max(80, size // len(groups[i]) - 60)))
        piece = "\n".join(lines)
        if len(piece) + 2 > room:
            break
        out.append(piece)
        room -= len(piece) + 2
    return "\n\n".join(out)
