"""Creates from start to finish: analysis, research, prototype, spec, tests, build and a real test (rules in docs/creation.md)."""
import json
import re
import time

import attachments
import film
import history
import parallel
import projects
import spec
from core import Refused, insert, lock, one, sql
from created import IN_BROWSER, find, scorecard, to_run
from orchestrator import choose
from pages import clean_report, page_in, tests_in
from script import Bad
from stages import ALONE, PAGES, field, material, may_edit
from tasks import MAX_PROMPT, create_task

TRIES, MAX_ASKS, MAX_ACTIVE = 3, 2, 10
WITH_FILES = ("analysis", "spec", "build")  # the other stages work from what these wrote
TRIAL_SECONDS = 180  # a prototype helps the spec, but a missing browser must not hold it


def put(c, **values):
    sql(f"UPDATE creations SET {','.join(k + '=?' for k in values)}, updated=? WHERE id=?", *values.values(), time.time(), c["id"])


def new_project(request):
    return projects.create(projects.free_name(" ".join(re.sub(r"[^\w .,-]", " ", request).split())[:50].strip() or "Skynet"), None)


def seen(ids):
    """The files of a creation. With pictures, refuse now instead of stopping halfway when no AI can see them."""
    given = attachments.check(ids or ())
    if any(f["pictures"] for f in given):
        choose("text", "medium", urgent=True, see=True)
    return given


def start(request, project=None, urgent=False, origin="web", attached=()):
    """Take a request from start to finish. Without a project, one is created for it. Returns its id."""
    if not isinstance(request, str) or not request.strip():
        raise Refused("no_prompt", "Describe what to create.")
    if len(request) > MAX_PROMPT:
        raise Refused("too_long", f"The request is too long (limit: {MAX_PROMPT} characters).")
    given, project = seen(attached), projects.linked(request, project)
    with lock:
        if one("SELECT COUNT(*) n FROM creations WHERE status='running'")["n"] >= MAX_ACTIVE:
            raise Refused("queue_full", "Too many creations at the same time.")
        home, now = projects.ensure(project)["id"] if project else new_project(request.strip()), time.time()
        history.remember(home, "request", origin, request.strip() + attachments.names(given))
        made = insert("INSERT INTO creations(project_id,request,own,urgent,stage,status,created,updated) VALUES(?,?,?,?,'analysis','running',?,?)",
                      home, request.strip(), int(not project), int(urgent is True), now, now)
        attachments.link([f["id"] for f in given], "creation", made)
        return made


def ask(c):
    """Create the task of the current stage."""
    project = projects.by_id(c["project_id"])
    prompt, extra, options = material(c, project)
    kind, files = options.pop("kind"), options.pop("files")
    given = [f["id"] for f in attachments.of("creation", c["id"])] if c["stage"] in WITH_FILES else ()
    if c["stage"] == "build" and c["parts"]:  # several AIs at once; if that fails, one of them goes on from there
        task = parallel.build(prompt, project["name"], json.loads(c["parts"]), kind=kind, urgent=bool(c["urgent"]), origin="creation", purpose="create",
                              creation=c["id"], step=c["stage"], attached=given, **options)  # the spec goes with each part by itself
        return put(c, task=task, parts=None, wait=None)
    # an AI that cannot take code or search the web may still do it as text, but not without the project's files
    tries = [(kind, files)] + ([] if options.get("edit") else [("text", files)] if project["repo"] else [("text", files), ("text", False)])
    for i, (kind, files) in enumerate(tries):
        try:
            task, _ = create_task(prompt, project["name"], kind, urgent=bool(c["urgent"]), origin="creation", purpose="create", extra=extra,
                                  creation=c["id"], step=c["stage"], files=files, attached=given, **options)
            return put(c, task=task, wait=None)
        except Refused as e:
            if e.code not in ("no_ai_ready", "no_project_ai", "no_project") or i == len(tries) - 1:
                raise


# ---- what each stage does with the answer


def go(c, stage, **values):
    put(c, stage=stage, tries=0, notes=None, wait=None, runs=c["runs"] + (stage in IN_BROWSER), **values)


def again(c, why):
    """The answer cannot be used. Try again, then give up saying why; a stage that only helps is skipped instead."""
    if c["tries"] + 1 < TRIES:
        return put(c, tries=c["tries"] + 1, notes=why[:4000])
    if c["stage"] == "research":
        return after_research(c)
    if c["stage"] == "prototype":
        return go(c, "spec")
    if c["stage"] == "audit":
        return finish(c)
    put(c, status="failed", notes=why[:4000], finished=time.time())
    history.remember(c["project_id"], "failure", "", why[:4000])


def after_analysis(c, t):
    text = t["result"]
    kind = re.search(r"document|app|animation|drawing|video|folder", field(text, "TYPE").lower())
    if not kind:
        return again(c, "The answer did not follow the format, starting with TITLE: and TYPE:.")
    ask_owner = field(text, "QUESTION")
    if ask_owner and c["asks"] < MAX_ASKS:
        history.remember(c["project_id"], "question", t["ai"], ask_owner)
        return put(c, status="question", question=ask_owner[:2000], asks=c["asks"] + 1)
    project, title = projects.by_id(c["project_id"]), " ".join(field(text, "TITLE").split())[:60]
    if c["own"] and title and title.isprintable() and not projects.find(title):  # a project made for this creation gets a real name
        sql("UPDATE projects SET name=? WHERE id=?", title, project["id"])
    kind = "app" if kind[0] == "folder" and not may_edit(project) else kind[0]
    kind = "film" if kind == "video" and film.ready() else kind  # without pictures and voice, a video is an animated page
    body = re.split(r"^[\W_]*ANALYSIS[\W_]*:?[ \t*_]*$", text, maxsplit=1, flags=re.M | re.I)
    prototype = re.search(r"sketch|twin", field(text, "PROTOTYPE").lower())
    history.remember(c["project_id"], "decision", t["ai"], body[-1].strip()[:6000])
    c = dict(c, prototype_ask=prototype and prototype[0])
    values = dict(title=title or c["request"][:60], type=kind, level="hard" if "hard" in field(text, "LEVEL").lower() else "medium", analysis=body[-1].strip()[:12_000],
                  research_ask=field(text, "RESEARCH")[:1000], prototype_ask=c["prototype_ask"])
    if values["research_ask"]:
        return go(c, "research", **values)
    after_research(c, **values)


def after_research(c, t=None, **values):
    if t:
        values["research"] = t["result"][:12_000]
    go(c, "prototype" if c["prototype_ask"] else "spec", **values)


def after_prototype(c, t):
    page = page_in(t["result"])
    go(c, "trial", prototype=page) if page else again(c, "The answer was not a complete HTML page. Make it smaller.")


def after_spec(c, t):
    text, _, tail = re.sub(r"\r", "", t["result"]).rpartition("EVALS")
    page = c["type"] in PAGES
    text, parts = parallel.cut_parts(text) if c["type"] == "folder" else (text, [])
    evals = [{"id": f"E{n}", "how": "test" if page and how.lower().startswith("t") else "review", "text": what.strip()[:400]}
             for n, how, what in re.findall(r"^[\W_]*E(\d{1,2})\W+(test|review)\b\W*(.+)$", tail, re.M | re.I)][:12]
    if not evals or not text.strip(" #*_\n"):
        return again(c, "The spec must end with a line EVALS: and lines such as: E1 [review] what must be true.")
    whole = f"{text.strip(' #*_')}\n\nEVALS\n" + "\n".join(f"{e['id']} [{e['how']}] {e['text']}" for e in evals)
    if len(whole) > projects.MAX_SPEC:
        return again(c, f"The spec is too long. Limit: {projects.MAX_SPEC} characters.")
    spec.accept(c["project_id"], whole, author=t["ai"])
    go(c, "tests" if any(e["how"] == "test" for e in evals) else "build", spec=whole, evals=json.dumps(evals), tests=None, parts=json.dumps(parts) if parts else None)


def after_tests(c, t):
    tests = tests_in(t["result"])
    if not tests or t["cut"]:
        return again(c, "The answer had no complete JavaScript with check(...).")
    # an eval without a test would never be proved: an AI judges it instead
    evals = [dict(e, how="test" if e["how"] == "test" and re.search(rf"\b{e['id']}\b", tests) else "review") for e in json.loads(c["evals"])]
    go(c, "build", tests=tests, evals=json.dumps(evals))


def after_audit(c, t):
    tests = tests_in(t["result"])
    go(c, "check", tests=tests) if tests and not t["cut"] else again(c, "The answer had no complete JavaScript with check(...).")


def after_build(c, t):
    result = t["result"] or ""
    if c["type"] in PAGES:
        result = page_in(result)
        if not result or t["cut"]:
            return again(c, "The answer was not a complete HTML page, or was cut. Write less code for the same result.")
    elif t["cut"]:
        return again(c, "The answer was cut before the end. Be more concise.")
    if c["type"] == "film":
        try:
            result = json.dumps(film.read(result))
        except Bad as e:
            return again(c, str(e))
    values = dict(result=result, verify=t["verify"], check_notes=t["notes"], author=t["ai"])
    if c["type"] in PAGES:  # even without tests, the page must open without errors
        return go(c, "check", **values)
    if c["type"] == "film":
        film.forget(c["id"])  # the video of an earlier version
        return go(c, "film", report=None, **values)
    put(c, **values)
    finish(find(c["id"]))


def finish(c):
    card = scorecard(c)
    good = bool(card) and all(e["ok"] for e in card)
    put(c, status="done" if good else "doubt", stage="end", finished=time.time(), notes=None if c["verify"] in ("ok", "fixed") else c["check_notes"], wait=None)
    result = c["result"] if c["type"] not in (*PAGES, "film") else f"{c['title']}: {c['type']} ready."
    history.remember(c["project_id"], "answer", c["author"] or "", f"{result}\n\nEvals: " + ", ".join(
        f"{e['id']} {'ok' if e['ok'] else 'FAILED' if e['ok'] is False else 'not checked'}" for e in card))


AFTER = {"analysis": after_analysis, "research": after_research, "prototype": after_prototype, "spec": after_spec, "tests": after_tests,
         "audit": after_audit, "build": after_build}


def step(c):
    if c["task"]:
        t = one("SELECT * FROM tasks WHERE id=?", c["task"])
        if t and not t["finished"]:
            return
        cost, tokens = parallel.used(t) if t else (0, 0)
        put(c, task=None, cost=c["cost"] + cost, tokens=c["tokens"] + tokens)
        c = find(c["id"])
        if t and t["status"] == "cancelled":
            return put(c, status="cancelled", finished=time.time())
        if not t or t["status"] == "failed" or not (t["result"] or "").strip():
            again(c, (t["notes"] or t["result"] or "No answer.") if t else "The task disappeared.")
        elif t["status"] == "question":  # only the analysis may ask, and it has its own field for that
            again(c, f"You asked: {t['result']}\n{ALONE}")
        else:
            AFTER[c["stage"]](c, t)
        c = find(c["id"])
    if c["status"] != "running":
        return
    if c["stage"] == "trial" and time.time() - c["updated"] > TRIAL_SECONDS:  # no browser came
        go(c, "spec")
        c = find(c["id"])
    if c["stage"] not in (*IN_BROWSER, "film"):
        ask(c)


def make_films():
    """In its own loop, because a video takes minutes."""
    film.work(put, again, finish, find)


def advance():
    """Called by the engine: move each creation one step when its task ended."""
    for row in sql("SELECT c.id, c.wait FROM creations c LEFT JOIN tasks t ON t.id=c.task WHERE c.status='running' "
                   "AND (c.task IS NULL OR t.id IS NULL OR t.finished IS NOT NULL) AND c.stage NOT IN ('check','film') AND (c.stage!='trial' OR c.updated<?) ORDER BY c.id",
                   time.time() - TRIAL_SECONDS):
        with lock:
            try:
                step(find(row["id"]))
            except Refused as e:  # cap, queue, no AI or computer now: wait and say why
                why = json.dumps({"code": e.code, "error": str(e)})
                if why != row["wait"]:
                    sql("UPDATE creations SET wait=? WHERE id=?", why, row["id"])


# ---- the real test in a browser


def next_page():
    """The oldest page waiting for a browser."""
    row = one("SELECT id FROM creations WHERE status='running' AND stage IN ('trial','check') ORDER BY updated LIMIT 1")
    if not row:
        return None
    c = find(row["id"])
    return {"id": c["id"], "run": c["runs"], "html": to_run(c)}


def ran(creation_id, run, report):
    """A browser ran the page. The first report of each run counts."""
    report = clean_report(report)
    with lock:
        c = find(creation_id)
        if not report or c["status"] != "running" or c["stage"] not in IN_BROWSER or c["runs"] != run:
            return
        if c["stage"] == "trial":
            return go(c, "spec", findings="\n".join(report["findings"] + ["Error: " + e for e in report["errors"]])[:6000])
        put(c, report=json.dumps(report))
        c = find(c["id"])
        nothing = c["tests"] and not report["passed"] and not report["failed"]
        if not (report["failed"] or report["errors"] or nothing):
            return finish(c)
        rounds = c["rounds"] + 1
        put(c, rounds=rounds)
        if rounds > 3:
            return finish(c)
        go(c, "audit" if c["tests"] and (rounds == 2 or nothing) else "build")


# ---- what the owner does


def reply(creation_id, text="", attached=()):
    """The answer to a question, a change to something finished, or, without text, another try of what failed."""
    text = text.strip() if isinstance(text, str) else ""
    if len(text) > 5000:
        raise Refused("too_long", "Use at most 5000 characters.")
    opened = projects.opened(find(creation_id)["project_id"], text)
    with lock:
        c = find(creation_id)
        if c["status"] in ("running", "cancelled") or (not text and c["status"] != "failed"):
            raise Refused("no_prompt", "Write the answer or the change.")
        before = [f["id"] for f in attachments.of("creation", creation_id)]
        given = seen([*before, *attachments.ids(attached)]) if attached else []
        attachments.link([f["id"] for f in given], "creation", creation_id)
        fresh = dict(status="running", tries=0, rounds=0, notes=None, finished=None, updated=time.time())
        if text:
            asked = c["status"] == "question"
            history.remember(c["project_id"], "decision" if asked else "request", "", text + attachments.names([f for f in given if f["id"] not in before]))
            fresh["request"] = f"{c['request']}\n\n" + (f"{c['question']}\n{text}" if asked else f"Change asked later:\n{text}")
            fresh["question"] = None
            if not asked and c["analysis"]:
                fresh.update(stage="analysis" if opened else "spec", report=None, findings=None, prototype=None)
        put(c, **{k: v for k, v in fresh.items() if k != "updated"})


def cancel(creation_id):
    with lock:
        c = find(creation_id)
        if c["status"] in ("running", "question"):
            put(c, status="cancelled", finished=time.time(), task=None)
            if c["task"]:
                parallel.cancel(c["task"])


def act(what, d):
    """What the page asks, under /api/creation."""
    if what == "":
        made = start(d.get("prompt"), d.get("project"), d.get("urgent"), attached=d.get("attached"))
        return {"id": made, "project_id": find(made)["project_id"]}
    if what == "/reply":
        reply(d.get("id"), d.get("text"), d.get("attached"))
    elif what == "/cancel":
        cancel(d.get("id"))
    elif what == "/ran":
        ran(d.get("id"), d.get("run"), d.get("report"))
    else:
        raise Refused("not_found", "not found")
    return {"ok": True}
