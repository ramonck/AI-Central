"""Runs Claude Code, Codex or Muse Code once and reads what it reports: answer, tokens, quota."""
import json
import os
import re
import subprocess
import threading
import time

from checks import AI_KEYS, RUNNING, WINDOWS, kill
from commands import ANSWERS, ASK, ESCALATE
from edits import MAX_RESULT
from project import describe, redact
from quota import seconds

QUOTA = re.compile(r"rate_limit_exceeded|(hit|reached) your (?:\w+ ){0,3}limit|usage limit|out of (?:extra )?(?:usage|credits)", re.I)
USAGE = ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")


def run(server, c, t, cmd, folder, prompt):
    # without API keys in the environment, the tools use your subscription login
    env = {k: v for k, v in os.environ.items() if k not in AI_KEYS}
    p = subprocess.Popen(cmd, cwd=folder, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                         text=True, encoding="utf-8", errors="replace", **({} if WINDOWS else {"start_new_session": True}))
    RUNNING.add(p)
    state, over = {"action": "", "stop": None, "tokens": {}, "searched": False}, threading.Event()
    deadline = time.time() + 60 * int(c.get("max_minutes", 30))

    def watch():
        while not over.wait(5):
            try:
                if server.call("beat", {"id": t["id"], "action": state["action"], "tokens": sum(list(state["tokens"].values()))})["cancel"]:
                    state["stop"] = "cancelled"
            except (OSError, ValueError):
                pass  # briefly offline: keep working
            if time.time() > deadline:
                state["stop"] = "timeout"
            if state["stop"]:
                return kill(p)

    errors = []
    reader = threading.Thread(target=lambda: errors.append(p.stderr.read()[-3000:]), daemon=True)
    reader.start()
    threading.Thread(target=watch, daemon=True).start()
    final, failed, tokens, resets, error = None, False, 0, None, ""
    try:
        try:
            p.stdin.write(prompt)
            p.stdin.close()
        except OSError:
            pass
        for line in p.stdout:
            try:
                e = json.loads(line)
            except ValueError:
                continue
            kind = e.get("type") or e.get("payload_type")
            if kind == "assistant":  # Claude Code
                m = e.get("message", {})  # one message may arrive in several events with the same usage
                state["tokens"][m.get("id")] = sum(int((m.get("usage") or {}).get(k) or 0) for k in USAGE)
                for block in e.get("message", {}).get("content", []):
                    if block.get("type") == "tool_use":
                        state["action"] = describe(block)
            elif kind == "rate_limit_event":
                info = e.get("rate_limit_info") or {}
                span = info.get("rateLimitType") or "plan"
                if type(info.get("utilization")) in (int, float) and info.get("resetsAt") and "overage" not in span:  # share of the plan already used
                    c.setdefault("quota", {})[span] = [info["utilization"], seconds(info["resetsAt"])]
                if info.get("status") == "rejected" and info.get("resetsAt"):
                    resets, c.setdefault("limit", {})[t["id"]] = seconds(info["resetsAt"]), span
            elif kind == "result":
                final, failed, u = e.get("result"), bool(e.get("is_error")), e.get("usage") or {}
                tokens = sum(int(u.get(k) or 0) for k in USAGE)
            elif kind in ("item.started", "item.completed"):  # Codex
                item = e.get("item") or {}
                if item.get("type") in ("command_execution", "file_change", "mcp_tool_call"):
                    state["stop"] = "forbidden"  # must never happen with its terminal off
                    break
                if item.get("type") == "agent_message":
                    final = item.get("text")
                elif item.get("type") == "web_search":
                    state["action"] = "WebSearch"
                    state["searched"] |= kind == "item.completed" and (item.get("action") or {}).get("type", "search") != "other"
            elif kind == "turn.completed":
                u = e.get("usage") or {}
                tokens += int(u.get("input_tokens") or 0) + int(u.get("output_tokens") or 0)
            elif kind == "tool.result":  # Muse Code: it was given no tool
                state["stop"] = "forbidden"
                break
            elif kind == "run.usage":
                models = (e.get("payload") or {}).get("models") or []
                tokens += sum(int(m.get(k) or 0) for m in models for k in ("input_tokens", "output_tokens"))
            elif kind and kind.startswith("run.terminal."):
                end = e.get("payload") or {}
                final, failed, error = end.get("text"), kind != "run.terminal.completed", str(end.get("reason") or "")
            elif kind in ("turn.failed", "error"):
                failed, error = kind == "turn.failed", str(e.get("message") or (e.get("error") or {}).get("message") or "")
        if state["stop"] != "forbidden":
            p.wait()
    finally:
        over.set()
        kill(p)
        p.wait()
        RUNNING.discard(p)
    reader.join(5)
    check = " If it could edit, check what changed in the project." if t["edit"] and not t.get("copied") else ""
    if state["stop"] == "forbidden":
        return "failed", "Stopped: the AI tried to use a forbidden tool.", tokens, None
    if state["stop"] == "cancelled":
        return "cancelled", "Cancelled." + check, tokens, None
    if state["stop"] == "timeout":
        return "failed", "Took too long." + check, tokens, None
    if final is None or failed or p.returncode:
        reason = "\n".join(x for x in (final, error, "".join(errors).strip()) if x) or "The AI ended without an answer."
        if resets or QUOTA.search(reason[:600]):
            if t["edit"] and not t.get("copied"):  # it may have stopped halfway, so repeating alone would be risky
                return "failed", "The subscription limit was reached." + check, tokens, None
            return "no_quota", "", tokens, resets
        return "failed", redact(reason)[:MAX_RESULT], tokens, None
    if ESCALATE in final[:60]:
        return "escalate", "", tokens, None
    if t["via"] == "codex" and t["web"] and not state["searched"] and ASK not in final[:40]:  # failed, so that another AI may do it
        return "failed", redact("The AI answered without searching the web, so this may be wrong or out of date:\n\n" + final)[:MAX_RESULT], tokens, None
    return "done", final if t["via"] in ANSWERS or t.get("edits") else redact(final)[:MAX_RESULT], tokens, None  # these: work() redacts after saving edits; the server, after applying them
