"""Muse Code: used only with every tool taken away, and only with a subscription. Its answers are in the format of version 1.5.4."""
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from common import Base
import balance
import commands
import costs
import job
import quota
import tasks
import workers

FAKE = """import json, sys
prompt = sys.argv[sys.argv.index("--prompt-file") + 1]
def say(kind, **payload): print(json.dumps({"schema_version": 1, "payload_type": kind, "payload": payload}), flush=True)
say("run.usage", models=[{"model": "muse-spark-1.3", "input_tokens": 30, "output_tokens": 5}], allowance=None)
%s
"""
DONE = 'say("run.terminal.completed", text=%s, reason=None)'
RESET = 1_800_000_000


class Server:
    def call(self, *_):
        return {"cancel": False}


class Muse(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.site, self.fake = Path(folder.name, "site"), Path(folder.name, "fake.py")
        self.site.mkdir()
        (self.site / "a.py").write_text("x = 1\n")

    def work(self, end, **task):
        self.fake.write_text(FAKE % end, "utf-8")
        real = commands.muse_command
        t = {"id": 1, "via": "muse", "project": None, "prompt": "Olá, faça isto", "edit": False, "level": "medium", "web": False, **task}
        p = {"folder": self.site, "edit": True, "share": True} if t["project"] else None
        with mock.patch.object(job, "muse_command", lambda program, *a: [sys.executable, str(self.fake), *real(program, *a)[1:]]):
            return job.work(Server(), {}, {"muse": "muse"}, t, p)

    def test_answer(self):
        self.assertEqual(self.work(DONE % 'open(prompt, encoding="utf-8").read()'), ("done", "Olá, faça isto", 35, None))

    def test_edits_from_excerpts(self):
        edit = "FILE: a.py\n<<<<<<< SEARCH\nx = 1\n=======\nx = 2\n>>>>>>> REPLACE"
        with mock.patch.object(job, "save_edits", return_value=("done", "saved", 0, None)) as save:
            status, text, *_ = self.work(DONE % repr(edit), project="site", edit=True)
        self.assertEqual((status, text, save.call_args[0]), ("done", "saved", (self.site, edit)))

    def test_any_tool_stops_it(self):
        status, text, *_ = self.work('say("tool.result", text="secret")\n' + DONE % '"secret"')
        self.assertEqual(status, "failed")
        self.assertNotIn("secret", text)

    def test_failures(self):
        end = 'say("run.terminal.failed", text="", reason=%r)\nsys.exit(1)'
        self.assertEqual(self.work(end % "API error 429: Usage limit reached (rate_limit_exceeded)")[0], "no_quota")
        self.assertEqual(self.work(end % "API error 500: broken")[0], "failed")
        self.assertEqual(self.work("pass")[0], "failed")

    def test_command_takes_everything_away(self):
        a = commands.muse_command("muse", "a <b>\n\"c\"", "q.md", "hard")
        for flag, value in (("--preset", "empty"), ("--approval-mode", "never"), ("--contributor-mode", "off"), ("--reasoning-effort", "high")):
            self.assertEqual(a[a.index(flag) + 1], value)
        for flag in ("--disable-shell", "--disable-write", "--disable-web-tools", "--no-foreign-personal-context"):
            self.assertIn(flag, a)
        self.assertNotIn("--trust-workspace", a)  # it would start the owner's connectors
        self.assertFalse(set("<>\n") & set("".join(a)))

    def test_old_version_is_not_used(self):
        flags = " ".join(commands.MUSE_OFF) + " --prompt-file --config"
        for text, ready in ((flags, True), (flags.replace("--preset", ""), False), ("", False)):
            with mock.patch.object(commands.subprocess, "run", return_value=mock.Mock(stdout=text)):
                self.assertEqual(commands.muse_ready("muse"), ready)

    def test_only_a_subscription(self):
        """With an API key, each task would be charged outside the monthly cap."""
        used = {"window": {"usedPercent": 40, "resetsAtMs": RESET * 1000, "windowDurationMins": 300}, "weekly": {"usedPercent": 12.5, "resetsAtMs": RESET * 1000}}
        for answer, plan, limits in (({"allowance": used, "reason": None}, True, {"five_hour": [0.4, RESET], "seven_day": [0.125, RESET]}),
                                     ({"allowance": None, "reason": "server_sent_no_usage"}, True, {}),
                                     ({"allowance": None, "reason": "api_key"}, False, {}), ({"allowance": None, "reason": "no_allowance"}, False, {}), (None, False, {})):
            with mock.patch.object(quota, "talk", return_value=answer):
                self.assertEqual((quota.muse_plan("muse"), quota.muse("muse")), (plan, limits))
                self.assertEqual(quota.no_muse_plan("muse"), (answer or {}).get("reason") == "no_allowance")


class OnTheServer(Base):
    def test_joins_the_other_plans(self):
        self.connect()
        self.assertNotIn("Muse Code", balance.strains())  # nobody offers it yet
        self.connect(("claude", "codex", "muse"))
        self.assertIn("Muse Code", balance.strains())
        costs.record_quotas({"muse": {"seven_day": [0.5, 4_000_000_000]}})
        self.assertEqual([q["used"] for r in balance.view()["plans"] if r["ai"] == "Muse Code" for q in r["limits"]], [0.5])

    def test_gets_only_shared_projects(self):
        self.connect(("muse",))
        self.refused("no_project_ai", tasks.create_task, "fix it", "site", edit=False, kind="code")
        a = tasks.create_task("fix it", "shared", edit=False, kind="code")[0]
        self.assertEqual(self.task(a)["ai"], "Muse Code")
        self.assertEqual(workers.next_task("pc", [{"name": "shared", "edit": True, "share": True}], ["muse"])["via"], "muse")


if __name__ == "__main__":
    unittest.main()
