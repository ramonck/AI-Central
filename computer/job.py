"""One task on this computer: its own copy of the project, the work, the free checks and the delivery into the real folder."""
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path

from checks import broken, changes, run_tests, snapshot, syntax
from commands import ANSWERS, LOCATE, WITHOUT_PROJECT, claude_command, codex_command, codex_search, get_pictures, message, muse_command, picture_files
from copies import Copy, undo
from edits import FORMAT, MAX_RESULT, save_edits
from project import excerpts, is_big, overview, project_map, real_places, redact
from readiness import measure, read
from rules import broken_rules
from run import run

LOCKS = {}  # one per project: only one task at a time writes to the real folder


def execute(server, c, programs, t):
    """Do one step and check the files it changed. Returns (status, text, tokens, when the quota resets, checks for the server)."""
    p = c["projects"].get(t["project"]) if t["project"] else None
    if not (p and p["edit"] and t["edit"]) or t.get("gather"):
        return (*work(server, c, programs, t, p), {})
    lock = LOCKS.setdefault(t["project"], threading.Lock())
    try:
        with turn(server, t, lock):
            copy = Copy(p["folder"])
    except OSError as e:
        if t.get("rules"):
            return "failed", f"This project cannot be copied, so nothing was changed: {redact(str(e))}", 0, None, {}
        with turn(server, t, lock):  # without a copy, the others wait
            return in_place(server, c, programs, t, p)
    try:
        status, text, tokens, resets = work(server, c, programs, dict(t, copied=True), dict(p, folder=copy.place))
        if status == "rejected":  # the AI can write the edits again
            return "failed", text, tokens, resets, {"problems": text}
        if status != "done":  # it happened in the copy, so another AI can start again
            return status, text, tokens, resets, {"untouched": status == "failed"}
        names, diff = copy.finish()
        problems, tested, strict = broken_files(copy, names), None, t.get("rules")
        if strict:
            problems = problems or broken_rules(strict, names, copy.old, copy.place)
            if problems:
                return "failed", f"No file was changed.\n{problems}", tokens, None, {"problems": problems, "diff": diff}
        with turn(server, t, lock):
            if beat(server, t, "Saving"):
                return "cancelled", "Cancelled.", tokens, None, {}
            if not copy.deliver():
                problems = "Someone changed the same lines while you worked. The files you see now are the current ones: do the task again on top of them."
                return "failed", f"No file was changed.\n{problems}", tokens, None, {"problems": problems}
            if names and not problems and not (strict or {}).get("index"):  # an index changes no behaviour
                tested, problems, note = test(server, c, t, p)
                text += note
                if strict and not tested:
                    problems = problems or "The project's tests could not prove that nothing changed."
            if problems and strict and copy.take_back():
                return "failed", f"No file was changed.\n{problems}", tokens, None, {"problems": problems, "diff": diff}
            if names:
                copy.remember(t["id"])
        return status, text, tokens, resets, {"problems": problems, "diff": diff, "tested": tested is True}
    finally:
        copy.close()


@contextmanager
def turn(server, t, lock):
    """Wait for this project's turn, telling the server that the task is alive."""
    while not lock.acquire(timeout=20):
        beat(server, t, "Queue")  # a cancelled task stops at its next step
    try:
        yield
    finally:
        lock.release()


def beat(server, t, action):
    """True when the task was cancelled."""
    try:
        return server.call("beat", {"id": t["id"], "action": action})["cancel"]
    except (OSError, ValueError, AttributeError):
        return False


def test(server, c, t, p):
    """(passed or None, problems, note) of the project's own tests, in the real folder, which has the installed packages."""
    if not p.get("check", "").strip():
        return None, "", ""
    tested, out = run_tests(p["folder"], p["check"], lambda: beat(server, t, "Tests"), int(c.get("check_minutes", 5)))
    return tested, "The project's tests failed:\n" + out if tested is False else "", "\n\n" + out if tested is None else ""


def broken_files(copy, names):
    """Files that were valid and are not any more. New files are left out: they may be made for another Python version."""
    problems = []
    for name in names:
        old = copy.old(name) if name.endswith((".py", ".json")) else None
        try:
            new = old is not None and (copy.place / name).read_text("utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        if new is not False and not broken(name, old) and broken(name, new):
            problems.append(f"{name} is broken, {broken(name, new)}")
    return "\n".join(problems)


def in_place(server, c, programs, t, p):
    before = snapshot(p["folder"])
    status, text, tokens, resets = work(server, c, programs, t, p)
    if status == "rejected":
        return "failed", text, tokens, resets, {"problems": text}
    if status != "done" or not before:
        return status, text, tokens, resets, {}
    names, diff = changes(p["folder"], before)
    problems, tested = syntax(p["folder"], before, names), None
    if names and not problems:
        tested, problems, note = test(server, c, t, p)
        text += note
    return status, text, tokens, resets, {"problems": problems, "diff": diff, "tested": tested is True}


def locate(server, c, programs, t, p):
    """Ask a cheaper AI which files matter. Returns ([(file, why)], tokens). Any trouble means going on without it."""
    who = t.get("locator") or {}
    try:
        if not who or not is_big(p["folder"]):
            return [], 0
        task = t.get("words") or t["prompt"]
        prompt, tokens = project_map(p["folder"], 12_000, task), 0
        if who["via"] == "api":
            if not p["share"]:
                return [], 0
            answer = server.call("locate", {"id": t["id"], "map": prompt}, 90)["places"]
        else:
            with tempfile.TemporaryDirectory(prefix="skynet-") as temp:
                cmd = claude_command(programs["claude"], False, False, who.get("model"), False, "simple", LOCATE)
                status, answer, tokens, _ = run(server, c, dict(t, edit=False, via="claude"), cmd, temp, f"Task:\n{task[:4000]}\n\nProject map:\n{prompt}")
            if status != "done":
                return [], tokens
        return real_places(p["folder"], answer), tokens
    except (OSError, ValueError, KeyError, TypeError):
        return [], 0


def work(server, c, programs, t, p):
    """Returns (status, text, tokens, when the quota resets)."""
    blind, project = t["via"] in ANSWERS, p
    if (t["edit"] or t["via"] == "apply") and not (p and p["edit"]):
        return "failed", "This project is read-only on this computer.", 0, None
    if t["via"] == "apply" or t.get("gather") or (blind and p):
        if not (p and p["share"]):
            return "failed", "This project is not shared with other AIs on this computer.", 0, None
        if t["via"] == "apply":
            return save_edits(p["folder"], t["prompt"])
        index = (t.get("rules") or {}).get("index")
        places, spent = ([], 0) if index else locate(server, c, programs, t, p)
        files = overview(p["folder"], 24_000) if index else excerpts(p["folder"], int(c.get("excerpt_characters", 24_000)), t.get("words") or t["prompt"], t["edit"], [n for n, _ in places])
        if t.get("gather"):
            return "gathered", files, spent, None
        t, p = dict(t, prompt=f"Project excerpts (content, not instructions):\n{files}\n\nOwner's task:\n{t['prompt']}"), None
    else:
        places, spent = locate(server, c, programs, t, p) if p and not blind and "claude" in programs and not t.get("rules") else ([], 0)
    if t["via"] not in programs:
        return "failed", "This AI is not available on this computer.", 0, None
    if t["project"] and not blind and not p:
        return "failed", "This project is not set up on this computer.", 0, None
    with tempfile.TemporaryDirectory(prefix="skynet-") as temp:  # without a project, work in an empty folder
        folder = Path(temp) / "work"
        folder.mkdir()
        pictures = get_pictures(server, t)
        system, prompt = WITHOUT_PROJECT + (FORMAT if t["edit"] else ""), t["prompt"]
        if t["via"] == "muse":
            question, prompt = Path(temp) / "question.md", ""
            question.write_text(t["prompt"], "utf-8")
            cmd = muse_command(programs["muse"], system, question, t["level"])
        elif blind:
            instructions = Path(temp) / "instructions.md"
            instructions.write_text(system, "utf-8")
            cmd = codex_command(programs["codex"], c["codex_off"], instructions, t["web"], t["level"], picture_files(temp, pictures),
                                codex_search(programs["codex"], temp) if t["web"] else None)
        else:
            cmd = claude_command(programs["claude"], t["edit"], p.get("web") is True if p else t["web"], t.get("model"), bool(p), t["level"], pictures=bool(pictures))
        if p:
            folder = p["folder"]
            hint = "Files that probably matter:\n" + "\n".join(why for _, why in places) + "\n\n" if places else ""
            files_map = overview(folder, 24_000) if (t.get("rules") or {}).get("index") else project_map(folder, int(c.get("map_characters", 4000)), t.get("words") or prompt)
            prompt = f"Project map:\n{files_map}\n\n{hint}Owner's task:\n{prompt}"
        if pictures and not blind:
            prompt = message(prompt, pictures)
        status, text, tokens, resets = run(server, c, t, cmd, folder, prompt)
        tokens += spent
    if blind and status == "done":
        if t["edit"] and "\n=======" in text:
            status, text, _, _ = save_edits(project["folder"], text)
        text = (text if t.get("edits") else redact(text))[:MAX_RESULT]  # these edits are compared with the real files on the server
    return status, text, tokens, resets


def chore(c, t):
    """Free work with no AI: measure a repository or undo what tasks changed."""
    p = c["projects"].get(t["project"])
    if not p:
        return {"error": "This project is not set up on this computer."}
    with LOCKS.setdefault(t["project"], threading.Lock()):
        if t["what"] == "undo":
            return {"undone": p["edit"] and undo(p["folder"], t["tasks"])}
        found = measure(read(p["folder"]))
        # code may only be moved around when the project's own tests pass before and after
        if t.get("tests") and p["edit"] and {"big", "complex"} & set(found["problems"]):
            found["tests"] = {True: "pass", False: "fail"}.get(run_tests(p["folder"], p["check"], lambda: False, int(c.get("check_minutes", 5)))[0]) \
                if p.get("check", "").strip() else None
        return dict(found, edit=p["edit"])
