"""Reads the creations: the result of each eval, what the page lists, and the pages to open or to test (they change in creation.py)."""
import json
import re

import attachments
import film
from core import Refused, one, sql
from pages import runnable
from stages import PAGES

IN_BROWSER = ("trial", "check")  # stages that wait for a browser, on a computer or on the open page


def find(creation_id):
    row = one("SELECT * FROM creations WHERE id=?", creation_id) if type(creation_id) is int else None
    if not row:
        raise Refused("not_found", "Creation not found.")
    return row


def scorecard(c):
    """Each eval with True, False or None (nobody could tell)."""
    evals, report, out = json.loads(c["evals"] or "[]"), json.loads(c["report"] or "null"), []
    for e in evals:
        named = re.compile(rf"\b{e['id']}\b")
        if e["how"] == "test":
            hits = lambda key: any(named.search(x.split(":")[0]) for x in (report or {}).get(key, []))
            ok = False if hits("failed") else True if hits("passed") else None
        else:
            ok = {"ok": True, "fixed": True, "doubt": False if named.search(c["check_notes"] or "") else None}.get(c["verify"])
        out.append(dict(e, ok=ok))
    if report and "pictures" in report:
        out += film.evals(report)
    elif report:
        out.append({"id": "opens", "how": "test", "text": "\n".join(report["errors"]), "ok": not report["errors"]})
    return out


def to_run(c):
    return runnable(c["prototype"], "", c["runs"]) if c["stage"] == "trial" else runnable(c["result"], c["tests"], c["runs"])


def next_page():
    """The oldest page waiting for a browser."""
    c = one("SELECT * FROM creations WHERE status='running' AND stage IN ('trial','check') ORDER BY updated LIMIT 1")
    return c and {"id": c["id"], "run": c["runs"], "html": to_run(c)}


LIGHT = "id,project_id,title,request,type,stage,status,question,notes,wait,task,runs,rounds,created,updated,finished,verify,choice"


def overview():
    """What the page lists: no big text."""
    rows = sql(f"SELECT {LIGHT}, prototype IS NOT NULL prototyped, tests IS NOT NULL tested, research_ask, prototype_ask, cost, tokens, "
               "(SELECT cost FROM tasks WHERE id=creations.task) now_cost, (SELECT tokens FROM tasks WHERE id=creations.task) now_tokens "
               "FROM creations ORDER BY id DESC LIMIT 40")
    given = attachments.named("creation", [r["id"] for r in rows])
    return [dict(r, attached=given.get(r["id"], []), request=r["request"][:300], choice=json.loads(r["choice"]) if r["choice"] else None, wait=json.loads(r["wait"]) if r["wait"] else None, cost=r["cost"] + (r["now_cost"] or 0),
                 tokens=r["tokens"] + (r["now_tokens"] or 0)) for r in rows]


def detail(creation_id):
    c = find(creation_id)
    return {"id": c["id"], "request": c["request"], "analysis": c["analysis"], "research": c["research"], "findings": c["findings"], "spec": c["spec"],
            "tests": c["tests"], "evals": scorecard(c), "result": None if c["type"] in PAGES else c["result"], "film": bool(c["type"] == "film" and film.file_of(c["id"])), "page": bool(c["type"] in PAGES and c["result"])}


def page_at(path):
    """The page behind /made/ID/page, /prototype or /run (with its tests), or None."""
    m = re.fullmatch(r"/made/(\d{1,12})/(page|prototype|run)", path)
    c = m and one("SELECT * FROM creations WHERE id=?", int(m[1]))
    if not c:
        return None
    if m[2] == "run":
        return to_run(c) if c["status"] == "running" and c["stage"] in IN_BROWSER else None
    return c["prototype"] if m[2] == "prototype" else c["result"] if c["type"] in PAGES else None
