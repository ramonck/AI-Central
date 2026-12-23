import sqlite3
import tempfile
import unittest
from pathlib import Path

from common import Base, TEMP
import central
import core
import tasks
import vault
import workers

SECRET = "my very private sentence"
OLD = """
  CREATE TABLE tasks(id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, prompt TEXT, context TEXT, edit INTEGER, computer TEXT,
    origin TEXT, status TEXT, stage TEXT DEFAULT 'do', executor TEXT, action TEXT, result TEXT, cancel INTEGER DEFAULT 0,
    created REAL, started REAL, finished REAL, beat REAL, kind TEXT, level TEXT, ai TEXT, pinned INTEGER,
    review INTEGER, reviewer TEXT, urgent INTEGER, schedule INTEGER, files TEXT, cost REAL DEFAULT 0, tokens INTEGER DEFAULT 0);
  CREATE TABLE schedules(id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT, prompt TEXT, kind TEXT, level TEXT, ai TEXT, review INTEGER,
    edit INTEGER, computer TEXT, frequency TEXT, day TEXT, hour TEXT, enabled INTEGER, next REAL);
  CREATE TABLE settings(key TEXT PRIMARY KEY, value TEXT);
"""


class Vault(Base):
    def on_disk(self, path=None):
        path = path or core.DB_PATH
        return b"".join(f.read_bytes() for f in path.parent.glob(path.name + "*"))

    def old_database(self, folder):
        """What the first version left on a server."""
        path = Path(folder) / "old.db"
        db = sqlite3.connect(path)
        db.executescript(OLD)
        for i in range(30):
            db.execute("INSERT INTO tasks(project,prompt,result,origin,status,created,finished,kind,ai) VALUES(?,?,?,'web','done',?,?,'text','Claude')",
                       ("site" if i % 2 else None, f"{SECRET} {i}", f"{SECRET} answer {i} " * 400, i + 1, i + 2))
        db.execute("INSERT INTO schedules(project,prompt,kind,frequency,hour,enabled,next) VALUES('site',?,'text','daily','08:00',0,1)", (SECRET,))
        db.commit()
        db.close()
        return path

    def test_known_answers(self):
        """Test cases 14 and 16-style checks from the GCM specification."""
        self.assertEqual(vault.gcm(bytes(32), bytes(12), bytes(16)),
                         (bytes.fromhex("cea7403d4d606b6e074ec5d3baf39d18"), bytes.fromhex("d0d1c8a799996bf0265b98b5d48ab919")))
        self.assertEqual(vault.gcm(bytes(32), bytes(12), b"")[1], bytes.fromhex("530f8afbc74536b9a963b4f1c4cb738b"))

    def test_round_trip_and_changes(self):
        for text in ("a", "olá 你好 🤖", "x" * 300_000):
            a, b = vault.seal(text), vault.seal(text)
            self.assertNotEqual(a, b)
            self.assertEqual(vault.unseal(a), text)
        for i in (0, 5, 20, len(a) - 1):
            broken = a[:i] + bytes([a[i] ^ 1]) + a[i + 1:]
            self.assertEqual(vault.unseal(broken), vault.DAMAGED)

    def test_nothing_readable_on_disk(self):
        self.connect()
        a, _ = tasks.create_task(SECRET, "site")
        b, _ = tasks.create_task(SECRET)
        self.connect()
        workers.heartbeat("pc", a, SECRET)
        workers.report("pc", a, "done", (SECRET + " ") * 5000)
        self.assertEqual(self.task(a)["prompt"], SECRET)
        self.assertEqual(self.task(b)["prompt"], SECRET)
        self.assertNotIn(SECRET.encode(), self.on_disk())
        core.sql("PRAGMA wal_checkpoint(TRUNCATE)")
        self.assertNotIn(SECRET.encode(), self.on_disk())

    def test_old_data_is_converted_and_can_go_back(self):
        before = core.DB_PATH
        core.db.close()
        with tempfile.TemporaryDirectory() as folder:
            try:
                core.DB_PATH = self.old_database(folder)
                self.assertIn(SECRET.encode(), self.on_disk())
                core.open_db()
                self.assertNotIn(SECRET.encode(), self.on_disk())
                rows = core.sql("SELECT * FROM tasks ORDER BY id")
                self.assertEqual([r["prompt"] for r in rows], [f"{SECRET} {i}" for i in range(30)])
                site = core.one("SELECT * FROM projects WHERE name='site'")
                self.assertEqual({r["project_id"] for r in rows if r["project"]}, {site["id"]})
                self.assertEqual(core.one("SELECT COUNT(*) n FROM history WHERE project_id=?", site["id"])["n"], 30)
                self.assertEqual({r["chat"] for r in rows}, {0})  # nothing old is erased early
                core.db.close()
                core.open_db()  # a second start changes nothing
                self.assertEqual(core.one("SELECT COUNT(*) n FROM history")["n"], 30)

                copy = Path(folder) / "copy.db"
                central.decrypted_copy(copy)
                self.assertRaises(FileExistsError, central.decrypted_copy, copy)
                plain = sqlite3.connect(copy)
                self.assertEqual(plain.execute("SELECT prompt FROM tasks ORDER BY id").fetchall(), [(f"{SECRET} {i}",) for i in range(30)])
                self.assertEqual(plain.execute("SELECT prompt FROM schedules").fetchone(), (SECRET,))
                self.assertEqual(plain.execute("SELECT COUNT(*) FROM history WHERE typeof(text)='blob'").fetchone(), (0,))
                plain.execute("INSERT INTO tasks(prompt) VALUES('an old version can write')")  # no trigger is left
                plain.close()
                core.db.close()
                core.DB_PATH = copy  # and forward again
                core.open_db()
                self.assertEqual(core.one("SELECT prompt FROM tasks WHERE id=1")["prompt"], f"{SECRET} 0")
            finally:
                core.db.close()
                core.DB_PATH = before
                core.open_db()

    def test_wrong_or_missing_key_stops_the_server(self):
        path = Path(TEMP.name) / "history.key"
        good = path.read_text()
        core.db.close()
        try:
            path.write_text("00" * 32)
            self.assertRaises(vault.VaultError, core.open_db)
            core.db.close()
            path.unlink()
            self.assertRaises(vault.VaultError, core.open_db)
            self.assertFalse(path.exists())  # never replaced by a new one
            core.db.close()
            core.open_db(unlock=False)  # commands such as a new password still work
            core.db.close()
        finally:
            path.write_text(good)
            core.open_db()


if __name__ == "__main__":
    unittest.main()
