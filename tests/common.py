"""Shared by all tests: import this first, because it sets the paths and a temporary database."""
import os
import struct
import sys
import tempfile
import unittest
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEMP = tempfile.TemporaryDirectory()
os.environ["SKYNET_DB"] = str(Path(TEMP.name) / "test.db")
os.environ["SKYNET_KEY"] = str(Path(TEMP.name) / "history.key")
sys.path[:0] = [str(ROOT / "server"), str(ROOT / "computer")]
import core  # noqa: E402
import people  # noqa: E402
import routes  # noqa: E402
import signin  # noqa: E402
import tasks  # noqa: E402
import team  # noqa: E402
import workers  # noqa: E402

PROJECTS = [{"name": "site", "edit": True}, {"name": "notes", "edit": False},
            {"name": "shared", "edit": True, "share": True}]


class Base(unittest.TestCase):
    def setUp(self):
        core.open_db()
        for table in ("tasks", "ais", "schedules", "tokens", "computers", "settings", "spending", "providers", "messages", "usage", "quotas", "channels", "episodes", "accounts", "projects", "history", "chores", "holds", "github", "catalog", "files", "attached", "vision", "creations", "about", "devices"):
            core.sql("DELETE FROM " + table)
        core.sql("DELETE FROM sqlite_sequence")  # ids start at 1 in every test
        core.db.close()
        core.open_db()
        for p in people.everyone()[1:] if people._db else ():
            people.erase(p)
        people.start()
        for table in ("people", "invites", "tokens"):
            people.rows("DELETE FROM " + table)
        people.start()  # one person, who has no name and no password yet
        people.rows("DELETE FROM sessions")
        signin.bad_logins.clear()

    def tearDown(self):
        with core.lock:  # closing while a server thread still reads would crash Python
            core.db.close()

    def connect(self, vias=("claude", "codex")):
        return workers.next_task("pc", PROJECTS, list(vias))

    def openrouter(self):
        core.sql("INSERT OR REPLACE INTO providers VALUES('openrouter','http://127.0.0.1:1/','key')")
        team.save_ai("Cheap", "x/mini", ["text"], "simple", 1)
        team.save_ai("Strong", "x/max", ["text"], "hard", 1)

    def task(self, task_id):
        return tasks.find_task(task_id)

    def refused(self, code, f, *a, **k):
        with self.assertRaises(core.Refused) as e:
            f(*a, **k)
        self.assertEqual(e.exception.code, code)


def png(width, height, rows):
    """A real picture without any library. rows: a filter byte and RGB values for each line."""
    chunk = lambda kind, body: struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(b"".join(rows))) + chunk(b"IEND", b""))
