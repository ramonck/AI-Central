from datetime import datetime

from common import Base
import core
import schedules
import tasks
import workers


class Tasks(Base):
    def test_checks(self):
        self.connect()
        self.refused("no_project", tasks.create_task, "x", project="../etc")
        self.refused("read_only", tasks.create_task, "x", project="notes", edit=True)
        self.refused("needs_project", tasks.create_task, "x", edit=True)
        self.refused("no_prompt", tasks.create_task, " ")

    def test_follow_up_context_is_capped(self):
        self.connect()
        a, _ = tasks.create_task("first", level="simple")
        self.connect()
        workers.report("pc", a, "done", "z" * 50_000)
        tasks.create_task("second", parent=a)
        prompt = self.connect()["prompt"]
        self.assertTrue(prompt.endswith("second"))
        self.assertLess(len(prompt), 7000)

    def test_other_computer_cannot_report(self):
        self.connect()
        a, _ = tasks.create_task("x")
        self.connect()
        workers.report("other", a, "done", "fake")
        self.assertEqual(self.task(a)["status"], "running")

    def test_schedule_runs_once(self):
        self.connect()
        at = datetime(2026, 1, 7, 8, 0, tzinfo=core.TZ).timestamp()  # a Wednesday
        day = lambda *a: datetime.fromtimestamp(schedules.next_run(*a, at), core.TZ).strftime("%a %d %H:%M")
        self.assertEqual(day("daily", None, "08:00"), "Thu 08 08:00")
        self.assertEqual(day("weekly", "wednesday", "07:00"), "Wed 14 07:00")
        self.assertEqual(day("weekly", "monday", "08:00"), "Mon 12 08:00")
        schedules.create_schedule("report", "weekly", "08:00", "monday")
        core.sql("UPDATE schedules SET next=1")
        schedules.run_schedules()
        schedules.run_schedules()
        self.assertEqual(len(core.sql("SELECT * FROM tasks")), 1)
        self.refused("bad_schedule", schedules.create_schedule, "x", "daily", "25:00")
