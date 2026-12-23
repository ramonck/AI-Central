"""The index of the owner's repositories: one short line about each, made by plain rules, so it costs no tokens (rules in docs/repositories.md)."""
import base64
import math
import re
import time

import github
from core import Refused, lock, one, setting, sql
from history import words_of
from project import redact

MOST = 500
LINE = 140  # characters an AI reads about a repository
WORDS = 60  # words of its README, only for the search made here: they never leave the server
LONG, SOON = 1800, 120  # seconds an index is good for: normally, and when a choice is about to be made


def listing(token):
    """What GitHub says of every repository the key opens, the last changed first."""
    for page in range(1, MOST // 100 + 1):
        part = github.call(token, f"/user/repos?sort=pushed&per_page=100&page={page}")
        yield from part
        if len(part) < 100:
            return


def repositories():
    """The list the page offers."""
    row = one("SELECT * FROM github")
    return {"login": row and row["login"], "new_token": github.NEW_TOKEN, "repositories": [github.about(r) for r in listing(row["token"])] if row else []}


def refresh(age=LONG):
    """Bring the list up to date with one call per 100 repositories. The files of none are opened."""
    token = github.access()
    if not token or time.time() - float(setting("catalog", 0)) < age:
        return
    sql("INSERT OR REPLACE INTO settings VALUES('catalog',?)", str(time.time()))  # first: a GitHub that fails is not asked again at once
    found = [r for r in listing(token) if not r.get("archived") and not r.get("disabled")]
    with lock:
        if github.access() != token:  # disconnected meanwhile
            return
        for r in found:
            said = " ".join(filter(None, [r.get("description"), " ".join(r.get("topics") or [])]))
            seen = github.about(r)
            sql("INSERT INTO catalog(name,changed,private,push,about) VALUES(?,?,?,?,?) ON CONFLICT(name) DO UPDATE SET changed=excluded.changed, "
                "private=excluded.private, push=excluded.push, about=excluded.about", seen["name"], r.get("pushed_at") or "", int(seen["private"]), int(seen["push"]), short(said))
        names = {r["full_name"] for r in found}
        for r in sql("SELECT name FROM catalog"):
            if r["name"] not in names:
                sql("DELETE FROM catalog WHERE name=?", r["name"])


def short(text, size=LINE):
    text = " ".join(redact(text).split())
    return text if len(text) <= size else text[:size].rsplit(" ", 1)[0]


def gist(readme):
    """The first sentence of a README that says something: no title, picture, badge, table or code."""
    for block in re.split(r"\n\s*\n", re.sub(r"```.*?(```|\Z)|<!--.*?-->|<[^>]+>", "", readme, flags=re.S)):
        text = re.sub(r"!\[[^\]]*\]\([^)]*\)|\[!\[.*?\)\]\([^)]*\)", "", block)
        text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text).replace("**", "").replace("`", "")
        text = " ".join(line for line in text.splitlines() if not re.match(r"\s*([#|>=]|---|[-*+] )", line)).strip(" *_`")
        if len(re.findall(r"\w{3,}", text)) >= 4:
            return text
    return ""


def read_next():
    """Read the README of one repository that changed. True when there was one."""
    if time.time() < float(setting("catalog_rest", 0)):
        return False
    r = one("SELECT * FROM catalog WHERE known IS NULL OR known!=changed ORDER BY changed DESC LIMIT 1")
    if not r:
        return False
    text, token = "", github.access()
    try:
        found = github.call(token, f"/repos/{r['name']}/readme")
        text = base64.b64decode((found.get("content") or "")[:40_000]).decode("utf-8", "ignore")
    except Refused as e:
        if e.code in ("github_limit", "github_key"):  # leave the calls that are left to the work itself
            sql("INSERT OR REPLACE INTO settings VALUES('catalog_rest',?)", str(time.time() + LONG))
            return False
    except (AttributeError, ValueError):
        pass
    words = sorted(words_of(redact(text)[:12_000]), key=len, reverse=True)[:WORDS]
    sql("UPDATE catalog SET known=?, gist=?, words=? WHERE name=?", r["changed"], short(gist(text)), " ".join(words), r["name"])
    return True


def rows():
    return sql("SELECT * FROM catalog")


def login():
    row = one("SELECT login FROM github")
    return row["login"] if row else ""


def bare(name):
    """Without the owner when it is the person: fewer tokens, and it reads better."""
    owner, _, rest = name.partition("/")
    return rest if owner.lower() == login().lower() else name


def find(name):
    """The repository an AI or the page named, or None."""
    name = name.strip(" `*\"'.").lower() if isinstance(name, str) else ""
    return next((r for r in sql("SELECT * FROM catalog") if name and name in (r["name"].lower(), bare(r["name"]).lower())), None)


def ranked(request):
    """[(score, repository)], best first: rare words in common weigh more; without any, the last changed first."""
    rows, wanted = sql("SELECT * FROM catalog WHERE name!=? ORDER BY changed DESC", setting("shelf", "")), words_of(request)  # its own copy is no place for work
    found = [wanted & (words_of(re.sub(r"[-_./]", " ", r["name"]) + " " + (r["about"] or "") + " " + (r["gist"] or "")) | set((r["words"] or "").split())) for r in rows]
    weight = {w: math.log(1 + len(rows) / sum(w in f for f in found)) for w in set().union(*found)}
    return sorted(((sum(weight[w] for w in f), r) for f, r in zip(found, rows)), key=lambda x: -x[0])


def lines(request, limit=3000):
    """The part of the index that goes to an AI: one line per repository, the likely ones first. Never more than `limit` characters."""
    out = []
    for _, r in ranked(request):
        line = f"{bare(r['name'])}: {r['about'] or r['gist'] or '(no description)'}" + ("" if r["push"] else " (read only)")
        if limit < len(line) + 1:
            break
        out.append(line)
        limit -= len(line) + 1
    return "\n".join(out)


def named(request):
    """The repository the owner calls by its name, when only one fits. A plain word such as "site" counts only after "repository"."""
    hits = []
    for r in sql("SELECT * FROM catalog WHERE push=1"):
        name = r["name"].split("/")[1]
        before = "" if re.search(r"[-_.\d]", name) else r"\b(?:repo|reposit[oó]rio|repository)\s+[\"'`]?"
        if re.search(before + r"(?<![\w-])" + re.escape(name) + r"(?![\w-])", request, re.I):
            hits.append(r["name"])
    return hits[0] if len(hits) == 1 else None

