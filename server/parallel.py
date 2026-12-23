"""Several AIs on one request at the same time: the parts, their order, and what holds a task back."""
import json
import re
import time

from core import Refused, lock, one, sql
from orchestrator import computers
from tasks import MAX_QUEUE, create_task

MAX_PARTS = 6
LINE = re.compile(r"^\W*(\d+)[.)]\s*(.+?)\s*\|\s*files:\s*(.+?)\s*(?:\|\s*after:\s*(.*?)\s*)?$", re.M | re.I)
# Goes at the end of a spec, so that dividing the work costs no extra call.
ASK_PARTS = f"""If parts of the work can be done at the same time without touching the same files, end with a line PARTS: and 2 to {MAX_PARTS} lines like these, \
where files are the ones only that part creates or changes, and after says which parts must be ready before. Otherwise leave it out:
1. short title | files: src/a.py, web/ | after: -
2. short title | files: src/b.py | after: 1"""


def cut_parts(text):
    """(the spec without its parts, the parts). No parts when nothing could run at the same time: one task is then cheaper."""
    m = None
    for m in re.finditer(r"^[\W_]*PARTS[\W_]*$", text, re.M):
        pass
    if not m:
        return text, []
    block = re.match(r"(?:\s*\n|[^\n]*\|[^\n]*(?:\n|\Z))*", text[m.end():])[0]
    rest, parts = (text[:m.start()].rstrip() + "\n\n" + text[m.end() + len(block):].lstrip()).strip(), []
    for number, title, files, after in LINE.findall(block)[:MAX_PARTS]:
        files = [f.strip(" `*") for f in files.split(",") if f.strip(" `*-")]
        before = {int(n) for n in re.findall(r"\d+", after or "")}
        needs = [i for i, p in enumerate(parts) if p["number"] in before or overlap(p["files"], files)]
        parts.append({"number": int(number), "title": title.strip(" *`")[:120], "files": files, "needs": needs})
    return rest, parts if any(independent(parts, i, j) for j in range(len(parts)) for i in range(j)) else []


def overlap(a, b):
    """Would two parts write to the same place? Unknown files count as yes."""
    clean = lambda f: f.rstrip("*").strip("./")
    return not a or not b or any(x == y or x == "" or y == "" or x.startswith(y + "/") or y.startswith(x + "/") for x in map(clean, a) for y in map(clean, b))


def independent(parts, i, j):
    """Neither waits for the other, directly or not."""
    seen, todo = set(), [j]
    while todo:
        for n in parts[todo.pop()]["needs"]:
            if n not in seen:
                seen.add(n)
                todo.append(n)
    return i not in seen


def words(request, parts, i):
    """What one AI is told: the whole request, its own part, and what to leave for the others."""
    p = parts[i]
    others = "\n".join(f"- {o['title']}: {', '.join(o['files'])}" for o in parts if o is not p)
    return (f"{request}\n\nSeveral AIs divide this request. Do only this part: {p['title']}.\nFiles of your part: {', '.join(p['files'])}.\n"
            f"Leave these to the others, and do not change their files nor the index of the project:\n{others}")


def start(project, prompts, **options):
    """`prompts`: a list of {prompt, needs: positions of earlier ones, ...options}. Returns the group: the id of its first task."""
    with lock:
        if one("SELECT COUNT(*) n FROM tasks WHERE status='queued'")["n"] + len(prompts) > MAX_QUEUE:
            raise Refused("queue_full", "The queue is full.")
        ids = []
        sql("SAVEPOINT parts")
        try:
            for n, p in enumerate(prompts):
                p = dict(options, **p)
                needs, rules = [ids[i] for i in p.pop("needs", [])], p.pop("rules", None)
                ids.append(create_task(p.pop("prompt"), project, **p)[0])
                sql("UPDATE tasks SET grp=?, part=?, parts=?, needs=?, rules=? WHERE id=?", ids[0], n + 1, len(prompts),
                    json.dumps(needs) if needs else None, json.dumps(rules) if rules else None, ids[-1])
        except BaseException:
            sql("ROLLBACK TO parts")
            raise
        finally:
            sql("RELEASE parts")
        return ids[0]


def build(request, project, parts, **options):
    """Divide one request that changes files."""
    return start(project, [{"prompt": words(request, parts, i), "needs": p["needs"]} for i, p in enumerate(parts)], purpose="build", edit=True, **options)


def state(group):
    """(status, tasks): running until every part ended, then done only if all of them worked."""
    tasks = sql("SELECT * FROM tasks WHERE grp=? ORDER BY id", group)
    if any(not t["finished"] for t in tasks):
        return "running", tasks
    return "done" if tasks and all(t["status"] == "done" for t in tasks) else "failed", tasks


def held(t):
    """Why a task must not start yet: 'parts' (another part comes first), 'tidy' (the repository is optimized first), or None."""
    if t["stage"] != "do" or t["rounds"] or t["started"]:
        return None
    if t["needs"] and one(f"SELECT 1 FROM tasks WHERE id IN ({','.join(str(int(i)) for i in json.loads(t['needs']))}) AND finished IS NULL"):
        return "parts"
    if t["project_id"] and t["purpose"] != "tidy":
        from optimize import holds  # optimize imports this file
        if holds(t["project_id"]):
            return "tidy"
    return None


def advance():
    """Called by the engine. A part cannot go on when the one it needs did not work."""
    with lock:
        for t in sql("SELECT * FROM tasks WHERE status='queued' AND needs IS NOT NULL AND purpose!='tidy' AND started IS NULL"):
            for i in json.loads(t["needs"]):
                need = one("SELECT status, part FROM tasks WHERE id=?", i)
                if not need or (need["status"] in ("failed", "cancelled", "question")):
                    why = f"Not started, because part {need['part'] if need else '?'} did not finish."
                    sql("UPDATE tasks SET status='cancelled', result=?, finished=? WHERE id=?", why, time.time(), t["id"])
                    break


def able(project, what):
    """Online computers that have this project and can do this free work, real computers before the server itself."""
    found = [c for c in computers() if c["online"] and what in c["can"] and any(p["name"] == project for p in c["projects"])]
    return sorted(found, key=lambda c: "(" in c["name"])
