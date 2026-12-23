"""How much of each plan is used, as the programs themselves report it: the owner's own login, no tokens, nothing sent to an AI."""
import json
import os
import subprocess
import tempfile
import threading
import time
from datetime import datetime

from checks import AI_KEYS, RUNNING, WINDOWS, kill
from commands import codex_limits_command

EVERY = 600  # seconds between two readings; also read after each task
MAX_WAIT = 25
SPANS = {300: "five_hour", 10080: "seven_day"}


def talk(cmd, messages, wanted):
    """Start a program, send lines of JSON and return the first answer that `wanted` accepts, or None."""
    env = {k: v for k, v in os.environ.items() if k not in AI_KEYS}
    with tempfile.TemporaryDirectory(prefix="skynet-") as folder:
        try:
            p = subprocess.Popen(cmd, cwd=folder, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                 text=True, encoding="utf-8", errors="replace", **({} if WINDOWS else {"start_new_session": True}))
        except OSError:
            return None
        RUNNING.add(p)
        stop = threading.Timer(MAX_WAIT, kill, [p])
        stop.start()
        try:
            p.stdin.write("".join(json.dumps(m) + "\n" for m in messages))
            p.stdin.flush()
            for line in p.stdout:
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                if isinstance(e, dict) and wanted(e):
                    return e
        except OSError:
            pass
        finally:
            stop.cancel()
            kill(p)
            p.wait()
            RUNNING.discard(p)
            p.stdout.close()
            try:
                p.stdin.close()
            except OSError:
                pass
    return None


def seconds(when):
    """A reset time in seconds, from a number or ISO text."""
    if isinstance(when, str):
        return datetime.fromisoformat(when.replace("Z", "+00:00")).timestamp()
    return when / 1000 if when > 1e11 else when


def claude(program):
    """{limit: [share used, when it resets]}. The same numbers as /usage. Marked experimental by Claude Code, so any surprise means no answer."""
    cmd = [program, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--tools", "", "--restricted", "--strict-mcp-config"]
    e = talk(cmd, [{"type": "control_request", "request_id": "1", "request": {"subtype": "get_usage", "skip_behaviors": True}}],
             lambda e: e.get("type") == "control_response")
    limits, found = (((e or {}).get("response") or {}).get("response") or {}).get("rate_limits") or {}, {}
    for span, q in limits.items():
        if span in ("five_hour", "seven_day", "seven_day_opus", "seven_day_sonnet") and q and q.get("utilization") is not None and q.get("resets_at"):
            found[span] = [q["utilization"] / 100, seconds(q["resets_at"])]
    return found


def chatgpt(program, off):
    """The same, from the interface Codex offers to other programs. Its limits are shared by everything that uses Codex in the account."""
    e = talk(codex_limits_command(program, off),
             [{"id": 0, "method": "initialize", "params": {"clientInfo": {"name": "skynet", "title": "Skynet", "version": "1"}, "capabilities": None}},
              {"method": "initialized"}, {"id": 1, "method": "account/rateLimits/read"}], lambda e: e.get("id") == 1)
    now, found = ((e or {}).get("result") or {}).get("rateLimits") or {}, {}
    for q in (now.get("primary"), now.get("secondary")):
        if q and q.get("resetsAt"):
            minutes = q.get("windowDurationMins") or 0
            found[SPANS.get(minutes) or ("month" if minutes >= 40_000 else "plan")] = [q["usedPercent"] / 100, seconds(q["resetsAt"])]
    return found


def muse_usage(program):
    """What `muse usage` says, or None. It is also how we know that a subscription answers, and not a key that charges per use."""
    return talk([program, "usage", "--json"], [], lambda e: "allowance" in e)


def muse_plan(program):
    e = muse_usage(program) or {}
    return bool(e.get("allowance")) or e.get("reason") == "server_sent_no_usage"  # the second: before the first use in a new window


def no_muse_plan(program):
    """Signed in, with an account that has no Muse Code plan: signing in again changes nothing."""
    return (muse_usage(program) or {}).get("reason") == "no_allowance"


def muse(program):
    now, found = (muse_usage(program) or {}).get("allowance") or {}, {}
    for key, span in (("window", "five_hour"), ("weekly", "seven_day")):
        q = now.get(key)
        if q and q.get("resetsAtMs"):
            found[span] = [q["usedPercent"] / 100, seconds(q["resetsAtMs"])]
    return found


class Reader:
    """Reads in the background, so that a slow answer never delays a task."""

    def __init__(self, programs, off):
        self.ways = {}
        if "claude" in programs:
            self.ways["claude"] = lambda: claude(programs["claude"])
        if "codex" in programs:
            self.ways["codex"] = lambda: chatgpt(programs["codex"], off)
        if "muse" in programs:
            self.ways["muse"] = lambda: muse(programs["muse"])
        self.fresh, self.last, self.next, self.thread = {}, 0, 0, None

    def read(self):
        for via, way in self.ways.items():
            try:
                found = way()
            except (AttributeError, KeyError, TypeError, ValueError, OSError):  # the program changed its answer
                found = {}
            if found:
                self.fresh[via] = found

    def soon(self):
        """A task ended: read again, but not more than once a minute."""
        self.next = min(self.next, self.last + 60)

    def take(self):
        """What was read since the last call. Starts a new reading when it is time."""
        found, self.fresh = self.fresh, {}
        if self.ways and time.time() >= self.next and not (self.thread and self.thread.is_alive()):
            self.last = time.time()
            self.next = self.last + EVERY
            self.thread = threading.Thread(target=self.read, daemon=True)
            self.thread.start()
        return found
